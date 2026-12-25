import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from struffle import api, db, publish, worker
from tests.test_publish import CHANNELS, POST, UPLOAD

STRUFFLE = Path(__file__).resolve().parent.parent
FACTS = UPLOAD.split("=== EVERY")[0] + "=== CHECK THESE FACTS BEFORE UPLOADING (do not paste) ===\n- the date\n- the painter\n"
SHORT = {"title": "t", "kind": "tip", "hook": "A hook", "caption": "c", "hashtags": ["#a"], "tags": ["x"],
         "lines": [{"text": "one two three", "visual": "v", "ai_prompt": "p"}, {"text": "four five", "visual": "v", "ai_prompt": "p"}]}
PAINTING = {"title": "t", "caption": "c", "hashtags": ["#a"], "tags": ["x"], "facts_to_check": [], "pinned_comment": "p", "credits": ["c"],
            "chapters": [{"line": 0, "name": "n"}], "thumbnail": {"text": "?", "image": 0, "x": 0.5, "y": 0.5, "zoom": 1},
            "lines": [{"text": "शब्द एक दो", "image": 0, "x": 0.2, "y": 0.5, "zoom": 2}, {"text": "तीन", "image": 1, "x": 0.5, "y": 0.5, "zoom": 1}]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "library").mkdir()
    (tmp_path / ".secrets" / "tokens").mkdir(parents=True)
    (tmp_path / "channels.toml").write_text(CHANNELS, encoding="utf-8")
    for mod in (api, worker, publish, api.agents):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(api, "JOBS", tmp_path / "library")
    monkeypatch.setattr(publish, "CHANNELS", tmp_path / "channels.toml")
    monkeypatch.setattr(db, "PATH", tmp_path / "t.db")
    monkeypatch.setattr(api, "_auth_state", {})
    db.init()
    return tmp_path


@pytest.fixture
def client(env):
    return TestClient(api.app, base_url="http://127.0.0.1")


def _job(env, template="short", files=None, status="done", **params):
    job_id = db.add_job(template, "a", params or {"topic": "t"}, "t")
    folder = env / db.get(job_id)["job_dir"]
    folder.mkdir(parents=True)
    for name, content in (files or {}).items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8") if isinstance(content, str) else (folder / name).write_bytes(content)
    db.update(job_id, status=status)
    return job_id, folder


def test_post_info_for_both_formats_and_facts(env, client):
    short, _ = _job(env, files={"final.mp4": b"v", "post.txt": POST})
    r = client.get(f"/jobs/{short}/post").json()
    assert r["title"] == "A title" and r["tags"] == ["one", "two words", "three"] and r["facts"] == []
    paint, _ = _job(env, "painting-explainer", files={"p.mp4": b"v", "upload.txt": FACTS})
    assert client.get(f"/jobs/{paint}/post").json()["facts"] == ["the date", "the painter"]
    (env / db.get(paint)["job_dir"] / "upload.txt").write_text(FACTS.replace("- the date\n- the painter", "- none listed"), encoding="utf-8")
    assert client.get(f"/jobs/{paint}/post").json()["facts"] == []
    assert client.get(f"/jobs/{_job(env)[0]}/post").status_code == 404  # no post file yet


def test_list_shows_title_and_poster_for_finished_jobs_only(env, client):
    done, _ = _job(env, files={"final.mp4": b"v", "post.txt": POST})
    queued, _ = _job(env, status="queued", topic="my topic")
    jobs = {j["id"]: j for j in client.get("/jobs").json()}
    assert jobs[done]["title"] == "A title" and jobs[done]["poster"] == f"/jobs/{done}/poster" and jobs[done]["imported"] is False
    assert jobs[queued]["title"] == "my topic" and jobs[queued]["poster"] is None


def test_look_props_for_short_and_painting_have_no_media(env, client):
    short, _ = _job(env, files={"final.mp4": b"v", "script.json": json.dumps(SHORT)})
    p = client.get(f"/jobs/{short}/look", params={"style": "bold-yellow"}).json()
    assert p["voiceSrc"] == "" and p["musicSrc"] is None and p["accent"] == "#FFD600" and (p["width"], p["height"]) == (1080, 1920)
    assert [c["text"] for c in p["subtitles"]["captions"]] == "one two three four five".split()
    assert p["hook"]["text"] == "A hook" and all(s["kind"] == "none" and s["src"] == "" for s in p["scenes"]) and len(p["scenes"]) == 2
    assert p["durationInFrames"] > 30
    assert client.get(f"/jobs/{short}/look", params={"style": "neon"}).status_code == 422
    wide, _ = _job(env, "landscape", files={"script.json": json.dumps(SHORT)})
    w = client.get(f"/jobs/{wide}/look").json()
    assert (w["width"], w["height"]) == (1920, 1080) and w["subtitles"]["position"] == "bottom" and w["hook"]["text"] == "A hook"
    paint, _ = _job(env, "painting-explainer", files={"work/script.json": json.dumps(PAINTING)})
    q = client.get(f"/jobs/{paint}/look").json()
    assert (q["width"], q["height"]) == (1920, 1080) and q["voiceSrc"] == "" and all(s["kind"] == "none" for s in q["scenes"])
    episode, _ = _job(env, "episode")
    assert client.get(f"/jobs/{episode}/look").status_code == 404
    assert client.get(f"/jobs/{_job(env)[0]}/look").status_code == 404  # script not written yet


def test_thumbnail_from_an_image_or_a_frame_keeps_the_old_one(env, client, monkeypatch):
    job, folder = _job(env, files={"final.mp4": b"v"})
    url, calls = f"/jobs/{job}/thumbnail", []

    def fake_run(cmd, check):
        calls.append(cmd)
        if "99" not in cmd and "99.0" not in cmd:
            Path(cmd[-1]).write_bytes(b"NEW%d" % len(calls))
    monkeypatch.setattr(api.subprocess, "run", fake_run)
    assert client.get(f"/jobs/{job}").json()["thumbnail"] is None
    image = client.post("/uploads?name=mine.png", content=b"img", headers={"content-type": "application/octet-stream"}).json()["path"]
    r = client.put(url, json={"path": image}).json()
    assert (folder / "thumbnail.jpg").read_bytes() == b"NEW1" and client.get(r["thumbnail"]).content == b"NEW1" and "?v=" in r["poster"]
    assert client.put(url, json={"second": 2.5}).status_code == 200 and calls[1][calls[1].index("-ss") + 1] == "2.5"
    assert (folder / "thumbnail.jpg").read_bytes() == b"NEW2"
    assert client.put(url, json={"second": 99}).status_code == 422 and (folder / "thumbnail.jpg").read_bytes() == b"NEW2"  # past the end: nothing changes
    (env / "secret.jpg").write_bytes(b"x")
    for bad in ({}, {"path": image, "second": 1}, {"second": -1}, {"path": "secret.jpg"}, {"path": "library/_uploads/../../secret.jpg"}, {"path": "library/_uploads/none.png"}):
        assert client.put(url, json=bad).status_code == 422
    assert client.delete(url).json()["thumbnail"] is None and not (folder / "thumbnail.jpg").exists()
    assert sorted(p.read_bytes() for p in (env / "library" / "_previous").iterdir()) == [b"NEW1", b"NEW2"]
    assert client.put(f"/jobs/{_job(env, status='queued')[0]}/thumbnail", json={"second": 1}).status_code == 409


def test_poster_uses_thumbnail_or_one_cached_frame(env, client, monkeypatch):
    paint, _ = _job(env, "painting-explainer", files={"p.mp4": b"v", "thumbnail.jpg": b"THUMB"})
    assert client.get(f"/jobs/{paint}/poster").content == b"THUMB"
    short, _ = _job(env, files={"final.mp4": b"v"})
    calls = []

    def fake_run(cmd, check):
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"FRAME")

    monkeypatch.setattr(api.subprocess, "run", fake_run)
    assert client.get(f"/jobs/{short}/poster").content == b"FRAME" and client.get(f"/jobs/{short}/poster").content == b"FRAME"
    assert len(calls) == 1 and calls[0][0] == "ffmpeg"
    assert client.get(f"/jobs/{_job(env)[0]}/poster").status_code == 404  # no video


def test_import_old_folders_once(env, client, monkeypatch):
    jobs = env / "library"
    for rel, files in {"a-short": ["final.mp4", "post.txt"], "hindi/story": ["story.mp4", "upload.txt"], "episodes/ep1": ["ep1.mp4", "post.txt"], "landscape/tides": ["tides.mp4", "post.txt"],
                       "_cache/x": ["f.mp4", "post.txt"], "no-post": ["x.mp4"], "render-only": ["render.mp4", "post.txt"]}.items():
        (jobs / rel).mkdir(parents=True)
        for name in files:
            (jobs / rel / name).write_text(POST if name.endswith(".txt") else "v", encoding="utf-8")
    monkeypatch.setattr(api, "seconds", lambda video: 12.5)
    os.utime(jobs / "a-short" / "final.mp4", (1_700_000_000, 1_700_000_000))
    assert client.post("/jobs/import").json() == {"added": 4}
    assert client.post("/jobs/import").json() == {"added": 0}
    got = {j["job_dir"]: j for j in client.get("/jobs").json()}
    assert {d: (j["template"], j["channel"]) for d, j in got.items()} == {
        "library/a-short": ("short", "a"), "library/hindi/story": ("painting-explainer", "w"), "library/episodes/ep1": ("episode", "a"), "library/landscape/tides": ("landscape", "a")}  # by `templates`, else the first channel
    one = got["library/a-short"]
    assert one["created_at"].startswith("2023-11-1")  # the video file's date, not the day of the import
    assert one["imported"] and one["status"] == "done" and one["duration_s"] == 12.5 and one["title"] == "A title" and one["video"] == "/files/a-short/final.mp4"
    r = client.post(f"/jobs/{one['id']}/rerender")
    assert r.status_code == 409 and "outside the app" in r.json()["detail"]
    assert (jobs / "a-short" / "final.mp4").exists()  # nothing moved


def test_open_folder_only_inside_jobs(env, client, monkeypatch):
    opened = []
    monkeypatch.setattr(api.subprocess, "run", lambda cmd, check: opened.append(cmd[1]))
    monkeypatch.setattr(api.os, "startfile", lambda path: opened.append(str(path)), raising=False)  # Windows
    job, folder = _job(env)
    assert client.post(f"/jobs/{job}/open").status_code == 200 and opened[0] == str(folder.resolve())
    (env / "elsewhere").mkdir()
    db.update(job, job_dir="elsewhere")
    assert client.post(f"/jobs/{job}/open").status_code == 404 and len(opened) == 1


def test_ideas_list_and_generate(env, client, monkeypatch):
    (env / "topics.txt").write_text("# head\nfirst topic\n\nsecond topic\n", encoding="utf-8")
    assert client.get("/ideas").json() == {"topics": ["first topic", "second topic"]}

    def fake_ideas(n, theme, topics_file):
        assert (n, theme) == (5, "sleep")
        topics_file.write_text(topics_file.read_text(encoding="utf-8") + "new one\nnew two\n", encoding="utf-8")

    monkeypatch.setattr(api.make, "ideas", fake_ideas)
    assert client.post("/ideas/generate", json={"n": 5, "theme": "sleep"}).json() == {"added": 2}
    assert client.post("/ideas/generate", json={"n": 0}).status_code == 422
    monkeypatch.setattr(api.make, "ideas", lambda *a: (_ for _ in ()).throw(RuntimeError("limit hit")))
    r = client.post("/ideas/generate", json={})
    assert r.status_code == 502 and "limit hit" in r.json()["detail"]


def test_channels_show_sign_in_state_without_token_paths(env, client, monkeypatch):
    (env / ".secrets" / "tokens" / "a.json").write_text("SECRET-TOKEN", encoding="utf-8")
    got = {c["name"]: c for c in client.get("/channels").json()}
    assert got["a"]["signed_in"] and not got["w"]["signed_in"] and got["a"]["slots"] == ["daily 18:00"] and got["w"]["made_for_kids"] is True
    assert "SECRET-TOKEN" not in client.get("/channels").text and "token" not in got["a"]
    monkeypatch.setattr(publish, "auth", lambda name, log: None)
    assert client.post("/channels/w/auth").status_code == 202
    assert {c["name"]: c["auth"] for c in client.get("/channels").json()}["w"] == {"running": False, "error": None}

    def fail(name, log):
        raise RuntimeError("wrong account")

    monkeypatch.setattr(publish, "auth", fail)
    client.post("/channels/w/auth")
    assert {c["name"]: c["auth"] for c in client.get("/channels").json()}["w"]["error"] == "wrong account"
    assert client.post("/channels/nope/auth").status_code == 404
    api._auth_state["a"] = {"running": True, "error": None}
    assert client.post("/channels/a/auth").status_code == 409


def test_settings_say_yes_or_no_and_never_show_values(client, monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "super-secret-value")
    r = client.get("/settings")
    assert r.json()["pexels"] is True and "super-secret-value" not in r.text and "hindi" in r.json()["voices"]
    monkeypatch.delenv("PEXELS_API_KEY")
    assert client.get("/settings").json()["pexels"] is False


def test_worker_stores_the_video_length(env, monkeypatch):
    monkeypatch.setattr(worker.templates, "run", lambda *a: None)
    monkeypatch.setattr(worker, "seconds", lambda video: 12.5)
    with_video, _ = _job(env, status="queued", files={"final.mp4": b"v"})
    without_video, _ = _job(env, status="queued")
    assert worker.run_next() and worker.run_next()
    assert db.get(with_video)["duration_s"] == 12.5 and db.get(without_video)["duration_s"] is None


def test_init_adds_the_length_column_to_an_older_database(tmp_path, monkeypatch):
    old = tmp_path / "old.db"
    with sqlite3.connect(old) as c:
        c.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, template TEXT NOT NULL, channel TEXT NOT NULL DEFAULT '', params_json TEXT NOT NULL, "
                  "status TEXT NOT NULL DEFAULT 'queued', stage TEXT, pct INTEGER NOT NULL DEFAULT 0, job_dir TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
    monkeypatch.setattr(db, "PATH", old)
    db.init()
    assert "duration_s" in [r[1] for r in sqlite3.connect(old).execute("PRAGMA table_info(jobs)")]


def test_database_path_can_be_overridden_by_env(tmp_path):
    out = subprocess.run([sys.executable, "-c", "from struffle import db; print(db.PATH)"], cwd=STRUFFLE, check=True, capture_output=True, text=True,
                         env={"STRUFFLE_DB": str(tmp_path / "x.db"), "PATH": ""}).stdout.strip()
    assert out == str(tmp_path / "x.db")


@pytest.mark.skipif(not (STRUFFLE / "ui" / "dist" / "index.html").exists(), reason="UI not built (npm run build in ui/)")
def test_built_ui_is_served_at_root_and_api_routes_still_win(client):
    root = client.get("/")
    assert root.status_code == 200 and "text/html" in root.headers["content-type"] and "<div id=\"root\">" in root.text
    assert client.get("/templates").json()[0]["name"] == "short"
    assert client.get("/settings").status_code == 200


def _candidate(vid, **more):
    return {"video_id": vid, "channel": "a", "query": "q", "title": "t", "url": f"https://www.youtube.com/watch?v={vid}", "owner": "o", "published_at": "2026-01-01T00:00:00Z",
            "views": 10, "views_per_day": 1, "rights": "standard", "fetched_at": db._utc_now(), **more}


def test_scout_then_approve_a_topic(env, client, monkeypatch):
    def scout(channel, query, days):
        db.save_candidates([_candidate("v1"), _candidate("v2")])
        return ["v1", "v2"]

    def analyse(channel, topics_file):
        db.judge_candidate("v1", "a", "remake", "fits", "a new topic")
        db.judge_candidate("v2", "a", "skip", "no", "")
    monkeypatch.setattr(api.agents, "scout", scout)
    monkeypatch.setattr(api.agents, "analyse", lambda *a: (_ for _ in ()).throw(RuntimeError("no key")))
    assert client.post("/scout", json={"channel": "a", "query": "sleep"}).json() == {"found": 2, "problem": "no key"}
    assert client.post("/candidates/v1/approve", json={"channel": "a"}).status_code == 409  # not judged yet
    monkeypatch.setattr(api.agents, "analyse", analyse)
    assert client.post("/scout", json={"channel": "a", "query": "sleep"}).json()["problem"] is None

    (env / "topics.txt").write_text("old topic", encoding="utf-8")  # no line break at the end
    assert client.post("/candidates/v1/approve", json={"channel": "a"}).json() == {"added": True, "topic": "a new topic"}
    assert client.post("/candidates/v1/approve", json={"channel": "a"}).json()["added"] is False
    assert (env / "topics.txt").read_text(encoding="utf-8") == "old topic\na new topic\n"
    assert {r["video_id"]: r["added"] for r in client.get("/candidates?channel=a").json()} == {"v1": True, "v2": False}
    assert client.post("/candidates/v2/approve", json={"channel": "a"}).status_code == 409
    assert client.post("/candidates/v1/approve", json={"channel": "w"}).status_code == 404


def test_scout_errors_and_old_rows(env, client):
    (env / ".secrets" / "tokens" / "a.json").unlink(missing_ok=True)
    r = client.post("/scout", json={"channel": "a", "query": "sleep"})
    assert r.status_code == 400 and "Settings" in r.json()["detail"]
    assert client.post("/scout", json={"channel": "a", "query": ""}).status_code == 422
    db.save_candidates([_candidate("old", fetched_at="2020-01-01T00:00:00Z")])
    assert client.get("/candidates?channel=a").json() == []


def test_ideas_from_channel(env, client, monkeypatch):
    perf = {"start": "s", "end": "e", "shorts": {"best": [], "worst": []}, "long": {"best": [], "worst": []}}
    monkeypatch.setattr(api.agents, "performance", lambda c: perf)
    monkeypatch.setattr(api.agents, "strategy", lambda p, topics_file: ("calm wins", ["x"]))
    assert client.post("/ideas/from-channel", json={"channel": "a"}).json() == {**perf, "pattern": "calm wins", "topics": ["x"]}
    monkeypatch.setattr(api.agents, "performance", lambda c: (_ for _ in ()).throw(ValueError("too little data")))
    r = client.post("/ideas/from-channel", json={"channel": "a"})
    assert r.status_code == 400 and r.json()["detail"] == "too little data"
