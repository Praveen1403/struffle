import json

import pytest
from fastapi.testclient import TestClient

from struffle import api, db, worker

MB = 1024 * 1024
OCTET = {"content-type": "application/octet-stream"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Temp database and temp library/, paintings/, episodes/ folders; the worker thread never starts."""
    (tmp_path / "library").mkdir()
    (tmp_path / "paintings").mkdir()
    (tmp_path / "episodes").mkdir()
    for mod in (api, worker):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(api, "JOBS", tmp_path / "library")
    monkeypatch.setattr(db, "PATH", tmp_path / "t.db")
    db.init()
    return tmp_path


@pytest.fixture
def client(env):
    return TestClient(api.app, base_url="http://127.0.0.1")  # no `with`: lifespan (and its worker) stays off


def _job(client, template="short", **params):
    r = client.post("/jobs", json={"template": template, "params": params or {"topic": "walk"}})
    assert r.status_code == 201, r.text
    return r.json()


def _finished(env, client, files=("final.mp4",), script=None):
    """A done short job with files in its folder."""
    j = _job(client)
    folder = env / j["job_dir"]
    folder.mkdir(parents=True)
    for name in files:
        (folder / name).write_bytes(b"video")
    if script:
        (folder / "script.json").write_text(json.dumps(script), encoding="utf-8")
    db.update(j["id"], status="done")
    return j, folder


def test_queue_order_requeue_and_delete(env):
    a, b = db.add_job("short", "", {"topic": "é"}, "a"), db.add_job("short", "", {"topic": "b"}, "b")
    assert db.get(a)["params"] == {"topic": "é"} and db.get(a)["job_dir"] == f"library/api/{a}-a"
    assert [db.claim_next()["id"], db.claim_next()["id"], db.claim_next()] == [a, b, None]
    db.requeue_running()
    assert db.get(a)["status"] == db.get(b)["status"] == "queued"
    db.claim_next()
    assert not db.delete_if_queued(a) and db.delete_if_queued(b) and db.get(b) is None
    with pytest.raises(ValueError):
        db.update(a, template="x")


def test_worker_runs_oldest_first_and_survives_a_failure(env, monkeypatch):
    mid = []

    def fake_run(template, params, job_dir, progress):
        if params["topic"] == "bad":
            raise RuntimeError("boom")
        progress("render", 80)
        mid.append([(j["stage"], j["pct"]) for j in db.list_jobs() if j["status"] == "running"])
        mid.append(job_dir)

    monkeypatch.setattr(worker.templates, "run", fake_run)
    bad, good = db.add_job("short", "", {"topic": "bad"}, "bad"), db.add_job("short", "", {"topic": "good"}, "good")
    assert [worker.run_next(), worker.run_next(), worker.run_next()] == [True, True, False]
    assert db.get(bad)["status"] == "failed" and "boom" in db.get(bad)["error"]
    assert db.get(good)["status"] == "done" and db.get(good)["pct"] == 100
    assert mid == [[("render", 80)], env / f"library/api/{good}-good"]


def test_create_list_get_and_templates(client):
    j = client.post("/jobs", json={"template": "short", "channel": "my-channel", "params": {"topic": "walk", "junk": 1}}).json()
    assert j["status"] == "queued" and j["params"] == {"topic": "walk"} and j["video"] is None
    assert client.get("/jobs").json()[0]["id"] == j["id"]
    assert client.get(f"/jobs/{j['id']}").json()["channel"] == "my-channel"
    assert client.get("/jobs/999").status_code == 404
    t = client.get("/templates").json()
    assert [x["name"] for x in t] == ["short", "landscape", "painting-explainer", "episode"] and all("run" not in x for x in t)


def test_bad_requests_are_refused(client, env):
    post = lambda **body: client.post("/jobs", json=body).status_code
    assert post(template="nope") == 422
    assert post(template="short", params={}) == 422
    assert post(template="short", params={"topic": "x", "style": "neon"}) == 422
    assert post(template="short", params={"topic": "x" * 501}) == 422
    assert post(template="short", channel="Bad Channel", params={"topic": "x"}) == 422
    (env / "secret.jpg").write_bytes(b"x")
    (env / "paintings" / "a.jpg").write_bytes(b"x")
    paint = lambda **p: post(template="painting-explainer", params={"topic": "t", **p})
    assert paint(images=[str(env / "secret.jpg")]) == 422          # outside the allowed folders
    assert paint(images=["../secret.jpg"]) == 422
    assert paint(images=["paintings/a.jpg"], minutes=99) == 422
    assert paint(images=["paintings/missing.jpg"]) == 422
    assert paint(images=["paintings/a.jpg"], minutes=2) == 201
    assert client.get("/jobs").json()[0]["params"]["images"] == [str(env / "paintings" / "a.jpg")]  # stored absolute
    body = '{"template": "short", "params": {"topic": "x"}}'
    assert client.post("/jobs", content=body, headers={"content-type": "text/plain"}).status_code == 422  # not sendable cross-site
    assert client.get("/templates", headers={"host": "evil.example"}).status_code == 400


def test_delete_only_while_queued(client):
    a, b = _job(client)["id"], _job(client)["id"]
    assert client.delete(f"/jobs/{a}").status_code == 200 and client.get(f"/jobs/{a}").status_code == 404
    db.claim_next()
    assert client.delete(f"/jobs/{b}").status_code == 409
    assert client.delete("/jobs/999").status_code == 404


def test_upload_checks_type_size_and_keeps_rejects_out_of_jobs(client, env):
    r = client.post("/uploads?name=../my pic.JPG", content=b"img", headers=OCTET)
    assert r.status_code == 201 and r.json()["path"].startswith("library/_uploads/") and r.json()["path"].endswith("-my_pic.JPG")
    assert (env / r.json()["path"]).read_bytes() == b"img"
    assert client.post("/uploads?name=run.exe", content=b"x", headers=OCTET).status_code == 415
    assert client.post("/uploads?name=a.jpg", content=b"x", headers={"content-type": "text/plain"}).status_code == 415
    assert client.post("/uploads?name=a.jpg", content=b"", headers=OCTET).status_code == 422
    assert client.post("/uploads?name=n.txt", content=b"x" * (MB + 1), headers=OCTET).status_code == 413
    assert len(list((env / "library" / "_uploads").iterdir())) == 1
    ok = client.post("/jobs", json={"template": "painting-explainer", "params": {"topic": "t", "images": [r.json()["path"]]}})
    assert ok.status_code == 201  # an uploaded file can be used right away


def test_script_edit_keeps_line_count(env, client):
    j, folder = _finished(env, client, script={"title": "t", "lines": [{"text": "one", "visual": "v"}, {"text": "two", "visual": "w"}]})
    url = f"/jobs/{j['id']}/script"
    assert [l["text"] for l in client.get(url).json()["lines"]] == ["one", "two"]
    assert client.put(url, json={"lines": ["only one"]}).status_code == 422
    assert client.put(url, json={"lines": ["a", " "]}).status_code == 422
    assert client.put(url, json={"lines": [" new one ", "new two"]}).status_code == 200
    saved = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    assert [l["text"] for l in saved["lines"]] == ["new one", "new two"] and saved["lines"][0]["visual"] == "v"
    db.update(j["id"], status="running")
    assert client.put(url, json={"lines": ["a", "b"]}).status_code == 409
    n = client.post("/jobs", json={"template": "episode", "params": {}})
    assert n.status_code == 422  # missing episode and clips
    assert client.get("/jobs/999/script").status_code == 404


def test_rerender_moves_the_video_aside_and_requeues(env, client):
    j, folder = _finished(env, client, files=("final.mp4", "render.mp4"))
    assert client.get(f"/jobs/{j['id']}").json()["video"] == f"/files/api/{j['id']}-walk/final.mp4"
    r = client.post(f"/jobs/{j['id']}/rerender")
    assert r.status_code == 200 and r.json()["status"] == "queued" and r.json()["video"] is None
    assert not (folder / "final.mp4").exists() and (folder / "render.mp4").exists()
    kept = list((env / "library" / "_previous").iterdir())
    assert len(kept) == 1 and kept[0].name.startswith(f"{j['id']}-final-") and kept[0].read_bytes() == b"video"
    assert client.post(f"/jobs/{j['id']}/rerender").status_code == 409  # already queued


def test_files_are_read_only_inside_jobs_and_support_ranges(env, client):
    j, _ = _finished(env, client)
    url = client.get(f"/jobs/{j['id']}").json()["video"]
    assert client.get(url).content == b"video"
    part = client.get(url, headers={"range": "bytes=0-1"})
    assert part.status_code == 206 and part.content == b"vi"
    (env / "secret.txt").write_text("no", encoding="utf-8")
    assert client.get("/files/%2e%2e/secret.txt").status_code == 404
    assert client.get("/files/api").status_code == 404
    assert client.post(url).status_code == 405


def test_events_report_state_then_end(env, client):
    j, _ = _finished(env, client)
    r = client.get(f"/jobs/{j['id']}/events")
    assert r.headers["content-type"].startswith("text/event-stream")
    assert '"status":"done"' in r.text.replace(" ", "")
    assert client.get("/jobs/999/events").status_code == 404
