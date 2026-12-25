from pathlib import Path

import pytest

from struffle.episode import build_props, card_seconds, post_text, read_episode, use_script_words

MINE = sorted(Path(__file__).resolve().parent.parent.glob("episodes/*/season-*/ep*.md"))  # your own storyboards, not in git
BOAT = Path(__file__).resolve().parent / "fixtures" / "ep01-the-paper-boat.md"
needs_storyboards = pytest.mark.skipif(not MINE, reason="no storyboards of your own in episodes/")


@needs_storyboards
def test_every_storyboard_can_be_read():
    eps = [read_episode(p) for p in MINE]
    assert eps and len(eps) == len({(e["season"], e["episode"]) for e in eps})
    assert all(e["hook"] and e["card"] and e["lesson"] for e in eps)


@needs_storyboards
def test_dialogue_matches_each_files_own_word_count():
    import re
    wrong = {}
    for p in MINE:
        want = int(re.search(r"Spoken words:\*\* (\d+)", p.read_text(encoding="utf-8"))[1])
        if len(read_episode(p)["words"]) != want:
            wrong[p.stem] = (len(read_episode(p)["words"]), want)
    assert not wrong


def test_captions_take_the_scripts_words_and_whispers_timing():
    w = lambda t, a, b: {"text": t, "startMs": a, "endMs": b}
    heard = [w("why", 0, 200), w("are", 200, 400), w("there", 400, 600), w("5J", 600, 800), w("ras?", 800, 1000), w("uh", 1000, 1100)]
    assert use_script_words(heard, "Why are there chairs?".split()) == [w("Why", 0, 200), w("are", 200, 400), w("there", 400, 600), w("chairs?", 600, 1100)]
    assert [c["text"] for c in use_script_words(heard[:3], "Oh, why are there five".split())] == ["Oh,", "why", "are", "there", "five"]
    assert use_script_words(heard, "completely different line here".split()) is None
    assert use_script_words([], ["a"]) is None and use_script_words([], []) == []


def test_a_storyboard_is_read():
    ep = read_episode(BOAT)
    assert (ep["season"], ep["episode"], ep["hook"], ep["card"]) == (1, 1, "The boat sank twice.", "Will it float?") and ep["words"][-2:] == ["It", "floats!"]


def test_post_never_uses_the_shorts_handle(monkeypatch):
    monkeypatch.setenv("CHANNEL_HANDLE", "@shorts")
    for k in ("SERIES_NAME", "SERIES_HANDLE", "SERIES_TAGS"):
        monkeypatch.delenv(k, raising=False)
    post = post_text(read_episode(BOAT))
    assert post == "TITLE\nThe Paper Boat | S1 E1\n\nDESCRIPTION\nA small plan beats a big rush.\n\nTAGS\nwhat a plan is\n"
    monkeypatch.setenv("SERIES_NAME", "Boat Tales")
    monkeypatch.setenv("SERIES_HANDLE", "@boats")
    monkeypatch.setenv("SERIES_TAGS", "boat tales, plans, animation, for families")
    post = post_text(read_episode(BOAT))
    assert post.startswith("TITLE\nThe Paper Boat | Boat Tales S1 E1\n") and "more @boats\n\n#boattales #plans #animation\n" in post
    assert post.endswith("TAGS\nboat tales, plans, animation, for families, what a plan is\n")


def test_other_files_are_rejected_and_hook_is_optional(tmp_path):
    bad = tmp_path / "x.md"
    bad.write_text("# notes", encoding="utf-8")
    with pytest.raises(ValueError):
        read_episode(bad)
    p = build_props("/v.mp4", [], None, 33, "Will it float?")
    assert p["hook"] is None and p["card"] == {"text": "Will it float?", "startSec": 31}


@needs_storyboards
def test_flow_prompts_keep_every_line_and_at_most_4_characters():
    import re
    for p in MINE:
        for shot in re.split(r"^### Shot ", p.read_text(encoding="utf-8"), flags=re.M)[1:-1]:  # the last one is the title card
            if "**Reuse:**" in shot:  # an earlier episode's clip, so there is nothing to generate
                continue
            prompt = re.search(r"```\n(.*?)\n```", shot, re.S)[1]
            assert re.findall(r': "([^"]*)"', prompt) == re.findall(r"^- \*\*[A-Z][A-Z .']*:\*\* (.+)$", shot, re.M), (p.name, shot[:20])
            assert len(re.search(r"\*\*Attach:\*\* (.+)$", shot, re.M)[1].split(", ")) <= 4, (p.name, shot[:20])
            a, b, c, d = map(int, re.search(r"\| (\d+):(\d+)-(\d+):(\d+)", shot).groups())
            length = int(re.search(r"\*\*Length:\*\* (\d+) s", shot)[1])
            assert 3 <= length <= 10 and length == c * 60 + d - a * 60 - b, (p.name, shot[:20])


def test_long_title_cards_stay_up_long_enough_to_read():
    assert card_seconds("That voice...") == 2 and card_seconds("word " * 10) == 4 and card_seconds("word " * 40) == 5
