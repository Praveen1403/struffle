from pathlib import Path

import pytest

from clipforge import make, neural, painting
from clipforge.templates import TEMPLATES, run

EPISODE = Path(__file__).resolve().parent.parent / "my-series" / "season-1" / "ep01-the-fifth-lunchbox.md"
LINE = {"text": " ".join(["word"] * 10), "visual": "forest", "ai_prompt": "p", "image": 0, "x": 0.5, "y": 0.5, "zoom": 1}


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Everything lands under tmp_path; every stage is faked; `renders` records each remotion call."""
    for mod in (make, painting, neural):
        monkeypatch.setattr(mod, "JOBS", tmp_path / "jobs")
        monkeypatch.setattr(mod, "PUBLIC", tmp_path / "public")
        monkeypatch.setattr(mod, "REMOTION", tmp_path)
    monkeypatch.setattr(make, "ROOT", tmp_path)
    monkeypatch.setattr(make, "BGM_SRC", tmp_path / "none.wav")
    renders = []

    def fake_run(cmd, **kw):
        renders.append(cmd[2:5])  # remotion render|still, entry file, composition id
        Path(cmd[5]).write_bytes(b"x")

    monkeypatch.setattr(make.subprocess, "run", fake_run)  # same module object as painting's and neural's subprocess
    # short
    monkeypatch.setattr("clipforge.script.write_script", lambda topic, **kw: {
        "title": "t", "kind": "tip", "hook": "h", "caption": "c", "hashtags": ["#a"], "tags": ["x"], "lines": [LINE] * 2})
    monkeypatch.setattr("clipforge.voice.make_voice", lambda lines, wav, voice, **kw: (Path(wav).write_bytes(b"x"), [(0, 1000), (1200, 2000)])[1])
    monkeypatch.setattr("clipforge.voice.duration_s", lambda wav: 2.0)
    monkeypatch.setattr("clipforge.align.align", lambda wav: [])
    monkeypatch.setattr("clipforge.visuals.fetch_scene_media", lambda lines, spans, pub, log: [{"src": "", "kind": "none"}] * len(lines))
    # painting
    monkeypatch.setattr(painting, "write_script", lambda *a, **kw: {
        "title": "t", "caption": "c", "hashtags": ["#a"], "tags": ["x"], "facts_to_check": [], "lines": [LINE],
        "chapters": [{"line": 0, "name": "n"}], "thumbnail": {**LINE, "text": "?"}, "pinned_comment": "p", "credits": ["c"]})
    monkeypatch.setattr(painting, "make_indic_voice", lambda texts, wav, voice, keep: (Path(wav).write_bytes(b"x"), [(0, 1000)])[1])
    monkeypatch.setattr(painting, "duration_s", lambda wav: 1.0)
    monkeypatch.setattr(painting, "aspect", lambda image: 0.75)
    monkeypatch.setattr(painting, "backdrop", lambda image: "b.jpg")
    # neural
    monkeypatch.setattr(neural, "join", lambda clips, card, music, out, tmp: out.write_bytes(b"x"))
    monkeypatch.setattr(neural, "captions_for", lambda clips, script, log: [])
    monkeypatch.setattr(neural, "seconds", lambda media: 10.0)
    return renders


def _check(name, params, sandbox, tmp_path):
    seen = []
    out = run(name, params, progress=lambda stage, pct: seen.append((stage, pct)))
    assert out.exists() and out.suffix == ".mp4"
    assert [s for s, _ in seen][-2:] == ["render", "done"] and seen[-1] == ("done", 100)
    assert TEMPLATES[name]["composition"] in {r[2] for r in sandbox}
    before = out.stat().st_mtime_ns
    seen.clear()
    assert run(name, params, progress=lambda stage, pct: seen.append((stage, pct))) == out  # second run skips everything
    assert seen == [("done", 100)] and out.stat().st_mtime_ns == before
    return out


def test_short_reaches_render(sandbox, tmp_path):
    out = _check("short", {"topic": "walk after meals"}, sandbox, tmp_path)
    assert out.parent == tmp_path / "jobs" / "walk-after-meals" and (out.parent / "post.txt").exists()


def test_painting_reaches_render(sandbox, tmp_path):
    img = tmp_path / "a.jpg"
    img.write_bytes(b"x")
    out = _check("painting-explainer", {"topic": "story", "images": [str(img)], "minutes": 0.5}, sandbox, tmp_path)
    assert out.parent == tmp_path / "jobs" / "hindi" / "story" and {"Thumbnail"} <= {r[2] for r in sandbox}


def test_neural_reaches_render(sandbox, tmp_path):
    out = _check("neural-episode", {"episode": str(EPISODE), "clips": ["c1.mp4"]}, sandbox, tmp_path)
    assert out.parent == tmp_path / "jobs" / "neural" / "s1e01-the-fifth-lunchbox"


def test_job_dir_overrides_folder(sandbox, tmp_path):
    out = run("short", {"topic": "x"}, job_dir=tmp_path / "jobs" / "mine")
    assert out.parent == tmp_path / "jobs" / "mine"


def test_bad_requests_are_rejected():
    with pytest.raises(ValueError, match="unknown template"):
        run("nope", {})
    with pytest.raises(ValueError, match="needs: topic"):
        run("short", {})
