from pathlib import Path

import pytest

from clipforge.neural import build_props, card_seconds, post_text, read_episode, use_script_words

KIDS = Path(__file__).resolve().parent.parent / "my-series"


def test_every_storyboard_can_be_read():
    eps = [read_episode(p) for p in sorted(KIDS.glob("season-*/ep*.md"))]
    assert len(eps) == len({(e["season"], e["episode"]) for e in eps}) == 60
    assert all(e["card"] and e["lesson"] for e in eps)
    assert eps[0]["hook"] == "She typed 4 words. A friend vanished." and eps[0]["card"] == "Who is the fifth kid?"


def test_dialogue_matches_each_files_own_word_count():
    import re
    wrong = {}
    for p in sorted(KIDS.glob("season-*/ep*.md")):
        want = int(re.search(r"Spoken words:\*\* (\d+)", p.read_text())[1])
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


def test_post_never_uses_the_daily_habits_handle(monkeypatch):
    monkeypatch.setenv("CHANNEL_HANDLE", "@mychannel")
    monkeypatch.delenv("NEURAL_HANDLE", raising=False)
    post = post_text(read_episode(KIDS / "season-1" / "ep01-the-fifth-lunchbox.md"))
    assert post.startswith("TITLE\nThe Fifth Lunchbox | My Series S1 E1\n") and "mychannel" not in post


def test_other_files_are_rejected_and_hook_is_optional(tmp_path):
    bad = tmp_path / "x.md"
    bad.write_text("# notes")
    with pytest.raises(ValueError):
        read_episode(bad)
    assert build_props("/v.mp4", [], None, 33)["hook"] is None


def test_omni_prompts_keep_every_line_in_order_and_run_8_to_10_seconds():
    import re
    for p in sorted(KIDS.glob("season-*/ep*.md")):
        board, omni = p.read_text().split("\n## your clips\n")
        want = [t.replace('"', "'") for t in re.findall(r"^- \*\*[A-Z][A-Z .']*:\*\* (.+)$", board.split("## Storyboard")[1], re.M)]
        prompts = re.findall(r"### Clip \d+ \| (\d+) s .*?```\n(.*?)\n```", omni, re.S)
        assert re.findall(r'says?[^":]*: "([^"]*)"', "\n".join(t for _, t in prompts)) == want, p.name
        for length, text in prompts:
            times = [(int(a), int(b)) for a, b in re.findall(r"^\[(\d+)-(\d+)s\]", text, re.M)]
            assert 8 <= int(length) <= 10 and times[0][0] == 0 and times[-1][1] == int(length), p.name
            assert all(a[1] == b[0] for a, b in zip(times, times[1:])), p.name
        assert read_episode(p)["card"] in omni.split("**Ending hook**")[1], p.name


def test_long_title_cards_stay_up_long_enough_to_read():
    assert card_seconds("That voice...") == 2 and card_seconds("word " * 10) == 4 and card_seconds("word " * 40) == 5
