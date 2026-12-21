import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipforge import api, db, publish, worker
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
    (tmp_path / "jobs").mkdir()
    (tmp_path / ".secrets" / "tokens").mkdir(parents=True)
    (tmp_path / "channels.toml").write_text(CHANNELS)
    for mod in (api, worker, publish):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(api, "JOBS", tmp_path / "jobs")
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
        (folder / name).write_text(content) if isinstance(content, str) else (folder / name).write_bytes(content)
    db.update(job_id, status=status)
    return job_id, folder


def test_post_info_for_both_formats_and_facts(env, client):
    short, _ = _job(env, files={"final.mp4": b"v", "post.txt": POST})
    r = client.get(f"/jobs/{short}/post").json()
    assert r["title"] == "A title" and r["tags"] == ["one", "two words", "three"] and r["facts"] == []
    paint, _ = _job(env, "painting-explainer", files={"p.mp4": b"v", "upload.txt": FACTS})
    assert client.get(f"/jobs/{paint}/post").json()["facts"] == ["the date", "the painter"]
    (env / db.get(paint)["job_dir"] / "upload.txt").write_text(FACTS.replace("- the date\n- the painter", "- none listed"))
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
    paint, _ = _job(env, "painting-explainer", files={"work/script.json": json.dumps(PAINTING)})
    q = client.get(f"/jobs/{paint}/look").json()
    assert (q["width"], q["height"]) == (1920, 1080) and q["voiceSrc"] == "" and all(s["kind"] == "none" for s in q["scenes"])
    neural, _ = _job(env, "neural-episode")
    assert client.get(f"/jobs/{neural}/look").status_code == 404
    assert client.get(f"/jobs/{_job(env)[0]}/look").status_code == 404  # script not written yet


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
    jobs = env / "jobs"
    for rel, files in {"a-short": ["final.mp4", "post.txt"], "hindi/story": ["story.mp4", "upload.txt"], "neural/ep1": ["ep1.mp4", "post.txt"],
                       "_cache/x": ["f.mp4", "post.txt"], "no-post": ["x.mp4"], "render-only": ["render.mp4", "post.txt"]}.items():
        (jobs / rel).mkdir(parents=True)
        for name in files:
            (jobs / rel / name).write_text(POST if name.endswith(".txt") else "v")
    monkeypatch.setattr(api, "seconds", lambda video: 12.5)
    os.utime(jobs / "a-short" / "final.mp4", (1_700_000_000, 1_700_000_000))
    assert client.post("/jobs/import").json() == {"added": 3}
    assert client.post("/jobs/import").json() == {"added": 0}
    got = {j["job_dir"]: j for j in client.get("/jobs").json()}
    assert {d: (j["template"], j["channel"]) for d, j in got.items()} == {
        "jobs/a-short": ("short", "my-channel"), "jobs/hindi/story": ("painting-explainer", "my-paintings"), "jobs/neural/ep1": ("neural-episode", "my-series")}
    one = got["jobs/a-short"]
    assert one["created_at"].startswith("2023-11-1")  # the video file's date, not the day of the import
    assert one["imported"] and one["status"] == "done" and one["duration_s"] == 12.5 and one["title"] == "A title" and one["video"] == "/files/a-short/final.mp4"
    r = client.post(f"/jobs/{one['id']}/rerender")
    assert r.status_code == 409 and "outside the app" in r.json()["detail"]
    assert (jobs / "a-short" / "final.mp4").exists()  # nothing moved


def test_open_folder_only_inside_jobs(env, client, monkeypatch):
    opened = []
    monkeypatch.setattr(api.subprocess, "run", lambda cmd, check: opened.append(cmd))
    job, folder = _job(env)
    assert client.post(f"/jobs/{job}/open").status_code == 200 and opened == [["open", str(folder.resolve())]]
    (env / "elsewhere").mkdir()
    db.update(job, job_dir="elsewhere")
    assert client.post(f"/jobs/{job}/open").status_code == 404 and len(opened) == 1


def test_ideas_list_and_generate(env, client, monkeypatch):
    (env / "topics.txt").write_text("# head\nfirst topic\n\nsecond topic\n")
    assert client.get("/ideas").json() == {"topics": ["first topic", "second topic"]}

    def fake_ideas(n, theme, topics_file):
        assert (n, theme) == (5, "sleep")
        topics_file.write_text(topics_file.read_text() + "new one\nnew two\n")

    monkeypatch.setattr(api.make, "ideas", fake_ideas)
    assert client.post("/ideas/generate", json={"n": 5, "theme": "sleep"}).json() == {"added": 2}
    assert client.post("/ideas/generate", json={"n": 0}).status_code == 422
    monkeypatch.setattr(api.make, "ideas", lambda *a: (_ for _ in ()).throw(RuntimeError("limit hit")))
    r = client.post("/ideas/generate", json={})
    assert r.status_code == 502 and "limit hit" in r.json()["detail"]


def test_channels_show_sign_in_state_without_token_paths(env, client, monkeypatch):
    (env / ".secrets" / "tokens" / "a.json").write_text("SECRET-TOKEN")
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
    assert r.json()["keys"]["PEXELS_API_KEY"] is True and "super-secret-value" not in r.text and "hindi" in r.json()["voices"]
    monkeypatch.delenv("PEXELS_API_KEY")
    assert client.get("/settings").json()["keys"]["PEXELS_API_KEY"] is False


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
    out = subprocess.run([sys.executable, "-c", "from clipforge import db; print(db.PATH)"], cwd=STRUFFLE, check=True, capture_output=True, text=True,
                         env={"STRUFFLE_DB": str(tmp_path / "x.db"), "PATH": ""}).stdout.strip()
    assert out == str(tmp_path / "x.db")


@pytest.mark.skipif(not (STRUFFLE / "ui" / "dist" / "index.html").exists(), reason="UI not built (npm run build in ui/)")
def test_built_ui_is_served_at_root_and_api_routes_still_win(client):
    root = client.get("/")
    assert root.status_code == 200 and "text/html" in root.headers["content-type"] and "<div id=\"root\">" in root.text
    assert client.get("/templates").json()[0]["name"] == "short"
    assert client.get("/settings").status_code == 200
