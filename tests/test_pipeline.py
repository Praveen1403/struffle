from struffle.align import to_captions
from struffle.make import build_props, is_duplicate, post_text, read_topics, scene_spans, short_name, slugify
from struffle.llm import is_limited
from struffle.script import WPM, clean_hashtags, clean_tags, system_prompt, validate
from struffle.visuals import pick_pexels_file


def _script(words_per_line=10, lines=8, kind="tip"):
    return {"title": "t", "kind": kind, "hook": "h", "caption": "c", "hashtags": ["#a", "b c", "#d"], "tags": ["x"],
            "lines": [{"text": " ".join(["word"] * words_per_line), "visual": "forest", "ai_prompt": "p"}] * lines}


def test_validate_word_ranges():
    assert validate(_script(10, 8)) is None                  # 80 words tip
    assert "words" in validate(_script(10, 15))              # 150 words is too long
    assert "words" in validate(_script(10, 7))               # 70 words is too short
    s = _script(10, 8, "story")
    assert validate(s) is None and s["kind"] == "tip"        # label follows length
    s = _script(10, 12, "tip")
    assert validate(s) is None and s["kind"] == "story"
    assert validate({**_script(), "hook": ""}) == "missing hook"
    assert validate({**_script(), "hook": "one two three four five six seven eight"}).startswith("hook is 8 words")


def test_landscape_length_and_prompt():
    three = _script(19, 30)  # 570 words
    assert validate(three, 3) is None and three["kind"] == "story"
    assert "add lines" in validate(three, 6) and "cut lines" in validate(three, 1)
    short, long = system_prompt().splitlines(), system_prompt(3).splitlines()
    assert "YouTube video scripts" in long[0] and f"about {3 * WPM} spoken words" in "\n".join(long)
    changed = [a.split(":")[0] for a, b in zip(short[1:], long[1:]) if a != b]
    assert len(short) == len(long) and changed == ["BODY", "LAST LINE", "VISUALS", "KIND", "LENGTH"]  # voice and safety rules stay


def test_post_has_three_hashtags_and_separate_blocks(monkeypatch):
    assert clean_hashtags(["#Morning Light", "morninglight", "#sleep", "calm", "extra"]) == ["#morninglight", "#sleep", "#calm"]
    assert "3 different hashtags" in validate({**_script(), "hashtags": ["#a", "a", "#A"]})
    assert clean_tags(["#Better Sleep", "better sleep", "a, b"]) == ["better sleep", "a b"]
    assert len(", ".join(clean_tags([f"some long tag {i}" for i in range(99)]))) <= 500
    script = {"title": "T", "caption": "C", "hashtags": ["#a", "#b", "#c"], "tags": ["x", "y z"]}
    monkeypatch.setenv("CHANNEL_HANDLE", "@me")
    post = post_text(script)
    assert post == "TITLE\nT\n\nDESCRIPTION\nC\n\nSubscribe for more @me\n\n#a #b #c\n\nTAGS\nx, y z\n"
    monkeypatch.delenv("CHANNEL_HANDLE")
    assert "Subscribe" not in post_text(script)


def test_usage_limit_is_told_apart_from_other_errors():
    assert is_limited({"is_error": True, "api_error_status": 429, "result": ""})
    assert is_limited({"is_error": True, "result": "You've hit your session limit"})
    assert not is_limited({"is_error": False, "result": "no limit to kindness"})
    assert not is_limited({"is_error": True, "result": "Not logged in"}) and not is_limited({})


def test_whisper_to_captions_glues_punctuation_and_skips_markers():
    data = {"transcription": [
        {"text": "[BLANK_AUDIO]", "offsets": {"from": 0, "to": 10}},
        {"text": " Walk", "offsets": {"from": 10, "to": 300}},
        {"text": ".", "offsets": {"from": 300, "to": 320}},
        {"text": " daily", "offsets": {"from": 400, "to": 700}},
    ]}
    assert to_captions(data) == [
        {"text": "Walk.", "startMs": 10, "endMs": 320},
        {"text": "daily", "startMs": 400, "endMs": 700},
    ]


def test_scene_spans_are_contiguous():
    assert scene_spans([[0, 900], [1080, 2000], [2180, 3000]], 3300) == [(0, 1080), (1080, 2180), (2180, 3300)]


def test_build_props_paths_and_duration():
    media = [{"src": "scene_00.mp4", "kind": "video"}, {"src": "", "kind": "none"}]
    p = build_props("s", _script(lines=2), [], media, [[0, 1000], [1200, 2000]], 2300, "warm")
    assert p["durationInFrames"] == 70
    assert p["scenes"][0]["src"] == "jobs/s/scene_00.mp4" and p["scenes"][1]["src"] == ""
    assert p["voiceSrc"] == "jobs/s/voice.wav"


def test_pick_pexels_prefers_long_enough_then_smallest_and_unused():
    vids = [
        {"id": 1, "duration": 2, "video_files": [{"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "short"}]},
        {"id": 2, "duration": 9, "video_files": [
            {"file_type": "video/mp4", "width": 2160, "height": 3840, "link": "4k"},
            {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "hd"},
            {"file_type": "video/mp4", "width": 720, "height": 1280, "link": "720p"},
            {"file_type": "video/mp4", "width": 540, "height": 960, "link": "sd"}]},
        {"id": 3, "duration": 9, "video_files": [{"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "landscape"}]},
    ]
    assert pick_pexels_file(vids, 4, set()) == (2, "hd")
    assert pick_pexels_file(vids, 4, {2}) == (1, "short")
    assert pick_pexels_file(vids, 4, {1, 2}) is None
    assert pick_pexels_file(vids, 4, set(), wide=True) == (3, "landscape")


def test_topics_and_dedupe(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("# head\nwalk after meals\n\n  # x\nsleep early\n", encoding="utf-8")
    assert read_topics(f) == ["walk after meals", "sleep early"]
    assert is_duplicate("why walking after meals helps digestion", ["walking after meals helps digestion"])
    assert not is_duplicate("listening to birdsong", ["walking after meals helps digestion"])
    assert slugify("Why Walking: is Great!") == "why-walking-is-great"
    assert short_name("Why drinking a glass of water first thing in the morning helps you wake up") == "drinking-glass-water-morning-wake"
    assert short_name("Why is the") == "why-is-the"
