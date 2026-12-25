from pathlib import Path

from struffle import painting
from struffle.painting import WPM, build_props, job_slug, line_captions, srt, upload_text, validate


def _script(**line):
    base = {"text": " ".join(["शब्द"] * WPM), "image": 0, "x": 0.5, "y": 0.5, "zoom": 1}
    return {"title": "t", "caption": "c", "hashtags": ["#a"], "tags": ["x"], "facts_to_check": [], "lines": [{**base, **line}],
            "chapters": [{"line": 0, "name": "शुरू"}], "thumbnail": {**base, "text": "क्यों?"}, "pinned_comment": "p", "credits": ["c"]}


def test_validate_focus_and_length():
    assert validate(_script(), 1, 1) is None
    assert "spoken words" in validate(_script(), 1, 5)
    assert "image must be" in validate(_script(image=1), 1, 1)
    assert "x and y" in validate(_script(x=1.4), 1, 1)
    assert "numbers" in validate(_script(zoom="2"), 1, 1)
    assert "chapters" in validate({**_script(), "chapters": [{"line": 1, "name": "x"}]}, 1, 1)


def test_srt_and_upload_text():
    out = srt(["एक दो। तीन", "चार"], [(0, 2000), (61200, 62000)])
    assert [l for l in out.splitlines() if l and not l.isdigit() and "-->" not in l] == ["एक दो।", "तीन", "चार"]
    assert out.startswith("1\n00:00:00,000 --> ") and "00:01:01,200 --> 00:01:02,000" in out
    text = upload_text({**_script(), "chapters": [{"line": 0, "name": "क"}, {"line": 1, "name": "ख"}]}, [(0, 2000), (61200, 62000)], "Amit")
    assert "00:00 क\n01:01 ख" in text and "Indic-Speak" in text


def test_captions_fill_each_line_in_order():
    caps = line_captions(["एक दो", "तीन"], [(0, 1000), (1200, 2000)])
    assert [c["text"] for c in caps] == ["एक", "दो", "तीन"]
    assert caps[0]["startMs"] == 0 and caps[0]["endMs"] == caps[1]["startMs"] and caps[1]["endMs"] == 1000
    assert (caps[2]["startMs"], caps[2]["endMs"]) == (1200, 2000)


def test_hindi_topics_get_their_own_folder():
    a, b = job_slug("प्रेस क्यों जली", Path("Ravi Varma.jpg")), job_slug("दूसरी कहानी", Path("Ravi Varma.jpg"))
    assert a.startswith("ravi-varma-") and a != b
    assert job_slug("the press fire", Path("x.jpg")) == "the-press-fire"
    assert job_slug("कहानी", Path("paintings/menaka/x.jpg")) == "menaka"


def test_props_are_landscape_with_focus():
    p = build_props("s", _script(x=0.2, zoom=3), ["painting_0.jpg"], [0.75], [(0, 1000)], 1300)
    assert (p["width"], p["height"]) == (1920, 1080)
    assert p["scenes"][0]["focus"] == {"x": 0.2, "y": 0.5, "zoom": 3, "aspect": 0.75, "backdrop": "jobs/s/painting_0_backdrop.jpg"}


def test_indic_voice_only_voices_missing_lines(tmp_path, monkeypatch):
    import json
    import numpy as np
    import soundfile as sf
    from struffle import voice
    asked = []

    def fake_run(cmd, check):
        jobs = json.loads(Path(cmd[-1]).read_text(encoding="utf-8"))
        asked.append([j["text"] for j in jobs])
        for j in jobs:
            sf.write(j["wav"], np.zeros(24000, dtype="float32"), 24000)

    monkeypatch.setattr(voice.subprocess, "run", fake_run)
    assert [len(s) for s, _ in voice._indic(["एक", "दो"], "Amit", tmp_path)] == [24000, 24000]
    voice._indic(["एक", "तीन"], "Amit", tmp_path)
    voice._indic(["एक", "तीन"], "Amit", tmp_path)
    assert asked == [["एक", "दो"], ["तीन"]]


def test_write_script_asks_the_ai_with_images_and_notes(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(painting, "ask", lambda messages, system, schema, images: (seen.update(text=messages[0]["content"], images=images), _script())[1])
    assert painting.write_script("topic", ["painting_0.jpg"], 1, "a fact", tmp_path)["title"] == "t"
    assert "FACT NOTES:\na fact" in seen["text"] and seen["images"] == [tmp_path / "painting_0.jpg"]
