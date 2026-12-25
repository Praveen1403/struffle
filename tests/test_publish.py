import datetime as dt
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from struffle import api, db, publish

CHANNELS = """
[a]
handle = "@a"
token = ".secrets/tokens/a.json"
timezone = "Asia/Kolkata"
category_id = "22"
made_for_kids = false
language = "en"
slots = ["daily 18:00"]

[w]
handle = ""
token = ".secrets/tokens/w.json"
timezone = "Asia/Kolkata"
category_id = "27"
made_for_kids = true
language = "hi"
slots = ["sat 18:00", "mon,thu 09:30"]
templates = ["painting-explainer"]
"""
NOW = dt.datetime(2026, 12, 21, 10, 0, tzinfo=dt.timezone.utc)  # a Monday, 15:30 in Kolkata
POST = "TITLE\nA title\n\nDESCRIPTION\nLine one.\n\nSubscribe\n\n#a #b #c\n\nTAGS\none, two words, three\n"
UPLOAD = "=== TITLE ===\nहिंदी शीर्षक\n\n=== DESCRIPTION ===\nविवरण\n\n00:00 शुरू\n\n=== TAGS (paste in one go) ===\nक, ख ग\n\n=== EVERY OTHER FIELD ===\nTITLE\nnot this\n"


@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "channels.toml").write_text(CHANNELS, encoding="utf-8")
    (tmp_path / ".secrets" / "tokens").mkdir(parents=True)
    (tmp_path / ".secrets" / "tokens" / "a.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".secrets" / "tokens" / "w.json").write_text("{}", encoding="utf-8")
    (tmp_path / "library").mkdir()
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    monkeypatch.setattr(publish, "CHANNELS", tmp_path / "channels.toml")
    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(api, "JOBS", tmp_path / "library")
    monkeypatch.setattr(db, "PATH", tmp_path / "t.db")
    db.init()
    return tmp_path


def _folder(env, name="j", extra=()):
    d = env / "library" / name
    d.mkdir(parents=True)
    (d / "final.mp4").write_bytes(b"video")
    (d / "post.txt").write_text(POST, encoding="utf-8")
    for f in extra:
        (d / f).write_bytes(b"x")
    return d


@pytest.fixture
def yt(monkeypatch):
    fake = MagicMock()
    fake.videos.return_value.insert.return_value.next_chunk.return_value = (None, {"id": "vid123"})
    fake.videos.return_value.list.return_value.execute.return_value = {"items": [{"processingDetails": {"processingStatus": "succeeded"}}]}
    monkeypatch.setattr(publish, "_service", lambda c: fake)
    return fake


def test_channels_file_is_checked(env):
    assert set(publish.load_channels()) == {"a", "w"}
    with pytest.raises(ValueError, match="unknown channel"):
        publish.config("nope")
    f = env / "channels.toml"
    f.write_text(CHANNELS.replace("made_for_kids = false\n", ""), encoding="utf-8")
    with pytest.raises(ValueError, match="made_for_kids"):
        publish.load_channels()
    f.write_text(CHANNELS.replace("made_for_kids = false", 'made_for_kids = "no"'), encoding="utf-8")
    with pytest.raises(ValueError, match="true or false"):
        publish.load_channels()
    f.write_text(CHANNELS.replace("daily 18:00", "daily 25:00"), encoding="utf-8")
    with pytest.raises(ValueError, match="bad slot"):
        publish.load_channels()


def test_read_post_handles_both_formats(env):
    d = _folder(env)
    assert publish.read_post(d) == {"title": "A title", "description": "Line one.\n\nSubscribe\n\n#a #b #c", "tags": ["one", "two words", "three"]}
    (d / "upload.txt").write_text(UPLOAD, encoding="utf-8")  # upload.txt wins, and sections after TAGS are not mixed in
    assert publish.read_post(d) == {"title": "हिंदी शीर्षक", "description": "विवरण\n\n00:00 शुरू", "tags": ["क", "ख ग"]}
    (d / "post.txt").write_text("TITLE\n" + "x" * 101 + "\n\nDESCRIPTION\nd\n", encoding="utf-8")
    (d / "upload.txt").unlink()
    with pytest.raises(ValueError, match="1-100"):
        publish.read_post(d)
    with pytest.raises(FileNotFoundError):
        publish.read_post(env / "library")


def test_parse_when_uses_channel_timezone_and_needs_lead_time(env):
    assert publish.parse_when("a", "2026-12-25T18:00", NOW) == "2026-12-25T12:30:00Z"            # no offset = Kolkata
    assert publish.parse_when("a", "2026-12-25T18:00:00+00:00", NOW) == "2026-12-25T18:00:00Z"
    assert publish.parse_when("a", "2026-12-21T10:16:00Z", NOW) == "2026-12-21T10:16:00Z"
    for early in ("2026-12-21T10:14:00Z", "2026-12-20T10:00:00Z"):
        with pytest.raises(ValueError, match="15 minutes"):
            publish.parse_when("a", early, NOW)


def test_next_free_slot(env):
    assert publish.next_free_slot("a", NOW) == "2026-12-21T12:30:00Z"                  # 18:00 Kolkata, same day
    db.add_upload("x", "a", "2026-12-21T12:30:00Z")
    assert publish.next_free_slot("a", NOW) == "2026-12-22T12:30:00Z"                  # taken, so tomorrow
    assert publish.next_free_slot("a", dt.datetime(2026, 12, 21, 12, 20, tzinfo=dt.timezone.utc)) == "2026-12-22T12:30:00Z"  # only 10 minutes ahead
    assert publish.next_free_slot("w", NOW) == "2026-12-24T04:00:00Z"                  # Monday 09:30 has passed, so Thursday 09:30
    db.add_upload("y", "w", "2026-12-24T04:00:00Z")
    assert publish.next_free_slot("w", NOW) == "2026-12-26T12:30:00Z"                  # then Saturday 18:00
    db.update_upload(db.add_upload("z", "w", "2026-12-26T12:30:00Z"), status="failed")  # failed uploads free their slot
    assert publish.next_free_slot("w", NOW) == "2026-12-26T12:30:00Z"


def test_send_uploads_private_with_publish_time(env, yt):
    d = _folder(env)
    up = publish.upload(d, "a", "2026-12-25T12:30:00Z")
    assert (up["status"], up["video_id"], up["error"], up["job_dir"]) == ("scheduled", "vid123", None, "library/j")
    kw = yt.videos.return_value.insert.call_args.kwargs
    assert kw["part"] == "snippet,status"
    assert kw["body"]["status"] == {"privacyStatus": "private", "publishAt": "2026-12-25T12:30:00Z", "selfDeclaredMadeForKids": False}
    assert kw["body"]["snippet"] == {"title": "A title", "description": "Line one.\n\nSubscribe\n\n#a #b #c", "tags": ["one", "two words", "three"],
                                     "categoryId": "22", "defaultLanguage": "en", "defaultAudioLanguage": "en"}
    yt.thumbnails.assert_not_called()  # a Short has no thumbnail or captions file
    yt.captions.assert_not_called()


def test_thumbnail_and_captions_follow_the_files(env, yt):
    d = _folder(env, extra=("thumbnail.jpg", "captions.srt"))
    up = publish.upload(d, "w", "2026-12-26T12:30:00Z")
    assert up["status"] == "scheduled" and up["error"] is None
    assert yt.thumbnails.return_value.set.call_args.kwargs["videoId"] == "vid123"
    assert yt.captions.return_value.insert.call_args.kwargs["body"] == {"snippet": {"videoId": "vid123", "language": "hi", "name": "Hindi"}}
    assert yt.videos.return_value.insert.call_args.kwargs["body"]["status"]["selfDeclaredMadeForKids"] is True


def test_a_failed_thumbnail_keeps_the_upload_scheduled(env, yt):
    yt.thumbnails.return_value.set.return_value.execute.side_effect = RuntimeError("too big")
    up = publish.upload(_folder(env, extra=("thumbnail.jpg",)), "a", "2026-12-25T12:30:00Z")
    assert up["status"] == "scheduled" and up["video_id"] == "vid123" and "thumbnail: too big" in up["error"]


def test_failures_are_recorded_and_can_be_retried_but_duplicates_cannot(env, yt):
    d = _folder(env)
    yt.videos.return_value.insert.return_value.next_chunk.side_effect = RuntimeError("quota")
    up = publish.upload(d, "a", "2026-12-25T12:30:00Z")
    assert up["status"] == "failed" and "quota" in up["error"]
    yt.videos.return_value.insert.return_value.next_chunk.side_effect = None
    again = publish.upload(d, "a", "2026-12-25T12:30:00Z")
    assert again["status"] == "scheduled" and again["id"] != up["id"]
    with pytest.raises(ValueError, match="already scheduled"):
        publish.begin(d, "a", "2026-12-26T12:30:00Z")
    publish.begin(d, "w", "2026-12-26T12:30:00Z")  # another channel is fine


def test_ctrl_c_marks_the_upload_failed_and_still_stops(env, yt):
    yt.videos.return_value.insert.return_value.next_chunk.side_effect = KeyboardInterrupt
    d = _folder(env)
    with pytest.raises(KeyboardInterrupt):
        publish.upload(d, "a", "2026-12-25T12:30:00Z")
    assert db.list_uploads()[0]["status"] == "failed"


def test_begin_needs_a_token_a_video_and_a_post_file(env):
    d = _folder(env)
    (env / ".secrets" / "tokens" / "a.json").unlink()
    with pytest.raises(FileNotFoundError, match="struffle auth a"):
        publish.begin(d, "a", "2026-12-25T12:30:00Z")
    (d / "post.txt").unlink()
    with pytest.raises(FileNotFoundError, match="post.txt"):
        publish.begin(d, "w", "2026-12-25T12:30:00Z")
    (d / "final.mp4").unlink()
    with pytest.raises(FileNotFoundError, match="no finished video"):
        publish.begin(d, "w", "2026-12-25T12:30:00Z")
    assert db.list_uploads() == []  # nothing was recorded


def test_sign_in_callback_ignores_other_paths_and_returns_the_url(env):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"

    def browser():
        time.sleep(0.3)
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/favicon.ico")
        urllib.request.urlopen(f"{base}/cb?code=abc&state=s").read()

    t = threading.Thread(target=browser)
    t.start()
    assert publish._wait_for_callback(f"{base}/cb", timeout=10) == f"{base}/cb?code=abc&state=s"
    t.join()


@pytest.fixture
def client(env):
    return TestClient(api.app, base_url="http://127.0.0.1")


def _done_job(env, channel="a"):
    job_id = db.add_job("short", channel, {"topic": "t"}, "t")
    d = env / db.get(job_id)["job_dir"]
    d.mkdir(parents=True)
    (d / "final.mp4").write_bytes(b"video")
    (d / "post.txt").write_text(POST, encoding="utf-8")
    db.update(job_id, status="done")
    return job_id


def test_schedule_route_picks_a_slot_and_starts_the_upload(env, client, monkeypatch):
    sent = []
    monkeypatch.setattr(publish, "send", lambda upload_id: sent.append(upload_id))
    job_id = _done_job(env)
    r = client.post(f"/jobs/{job_id}/schedule", json={"next_slot": True})
    assert r.status_code == 202, r.text
    row = r.json()
    assert row["status"] == "uploading" and row["publish_at"].endswith("Z") and row["job_id"] == job_id and row["channel"] == "a"
    assert sent == [row["id"]]
    assert client.post(f"/jobs/{job_id}/schedule", json={"next_slot": True}).status_code == 422  # already uploaded
    other = _done_job(env)
    when = client.post(f"/jobs/{other}/schedule", json={"next_slot": True}).json()["publish_at"]
    assert when > row["publish_at"]  # the first slot is taken, so the second job gets the next one


def test_schedule_route_refuses_bad_requests(env, client, monkeypatch):
    monkeypatch.setattr(publish, "send", lambda upload_id: None)
    queued = db.add_job("short", "a", {"topic": "t"}, "t")
    assert client.post(f"/jobs/{queued}/schedule", json={"next_slot": True}).status_code == 409
    job_id = _done_job(env)
    post = lambda **body: client.post(f"/jobs/{job_id}/schedule", json=body).status_code
    assert post() == 422                                               # neither publish_at nor next_slot
    assert post(publish_at="2099-12-25T18:00", next_slot=True) == 422  # both
    assert post(publish_at="2020-01-01T18:00") == 422                  # in the past
    assert post(publish_at="soon") == 422
    assert post(next_slot=True, channel="nope") == 422                 # unknown channel
    nochannel = _done_job(env, channel="")
    assert client.post(f"/jobs/{nochannel}/schedule", json={"next_slot": True}).status_code == 422
    assert client.post("/jobs/999/schedule", json={"next_slot": True}).status_code == 404


def test_schedule_listing_filters_by_time_and_links_to_studio(env, client):
    a = db.add_upload("x", "a", "2099-12-22T12:30:00Z")
    b = db.add_upload("y", "a", "2099-12-23T12:30:00Z")
    db.update_upload(a, video_id="vidA", status="scheduled")
    got = client.get("/schedule", params={"from": "2099-12-22", "to": "2099-12-23"}).json()
    assert [u["id"] for u in got] == [a] and got[0]["studio_url"] == "https://studio.youtube.com/video/vidA/edit"
    assert [u["id"] for u in client.get("/schedule", params={"from": "2099-12-22T12:30:01Z"}).json()] == [b]
    assert len(client.get("/schedule").json()) == 2 and client.get("/schedule", params={"to": "x"}).status_code == 422


def test_past_scheduled_uploads_show_as_published(env):
    old = db.add_upload("x", "a", "2020-01-01T00:00:00Z")
    db.update_upload(old, status="scheduled")
    assert db.list_uploads()[0]["status"] == "published"


def test_upload_now_private_has_no_publish_time_and_stays_out_of_slots(env, yt):
    d = _folder(env)
    id_ = publish.begin(d, "a", "2099-12-21T10:00:00Z", None, "private")
    publish.send(id_)
    kw = yt.videos.return_value.insert.call_args.kwargs
    assert kw["body"]["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    up = db.get_upload(id_)
    assert (up["status"], up["mode"], up["error"]) == ("scheduled", "private", None)
    assert db.taken_slots("a") == set()                      # not a slot
    assert db.list_uploads()[0]["status"] == "scheduled"     # and not flipped to "published" when its time has passed


def test_upload_now_public_is_marked_published(env, yt):
    d = _folder(env)
    id_ = publish.begin(d, "a", "2099-12-21T10:00:00Z", None, "public")
    yt.videos.return_value.insert.return_value.next_chunk.return_value = (None, {"id": "vid123", "status": {"privacyStatus": "public"}})
    publish.send(id_)
    assert yt.videos.return_value.insert.call_args.kwargs["body"]["status"] == {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    assert (db.get_upload(id_)["status"], db.get_upload(id_)["mode"]) == ("published", "public")


def test_public_upload_that_youtube_kept_private_says_so(env, yt):
    d = _folder(env)
    id_ = publish.begin(d, "a", "2099-12-21T10:00:00Z", None, "public")
    yt.videos.return_value.insert.return_value.next_chunk.return_value = (None, {"id": "vid123", "status": {"privacyStatus": "private"}})
    publish.send(id_)
    up = db.get_upload(id_)
    assert (up["status"], up["mode"]) == ("scheduled", "private") and "kept this video private" in up["error"]


def test_schedule_route_upload_now(env, client, monkeypatch):
    monkeypatch.setattr(publish, "send", lambda upload_id: None)
    a, b, c = _done_job(env), _done_job(env), _done_job(env)
    post = lambda job, **body: client.post(f"/jobs/{job}/schedule", json=body)
    assert post(a, now="public").status_code == 422                              # needs confirm
    assert post(a, now="public", confirm=True, next_slot=True).status_code == 422  # one choice only
    assert post(a, now="soon").status_code == 422
    r = post(a, now="private")
    assert r.status_code == 202 and r.json()["mode"] == "private" and r.json()["publish_at"].endswith("Z")
    r = post(b, now="public", confirm=True)
    assert r.status_code == 202 and r.json()["mode"] == "public"
    assert post(c, next_slot=True).json()["mode"] == "scheduled"
    assert post(a, now="private").status_code == 422                             # already uploaded to this channel


def test_edits_from_the_upload_window_are_what_gets_sent(env, yt):
    d = _folder(env)
    edits = {"title": "My own title", "description": "Short.", "tags": ["a", "b"], "category_id": "27", "language": "hi", "made_for_kids": True}
    id_ = publish.begin(d, "a", "2099-12-22T12:30:00Z", None, "scheduled", edits)
    publish.send(id_)
    body = yt.videos.return_value.insert.call_args.kwargs["body"]
    assert body["snippet"] == {"title": "My own title", "description": "Short.", "tags": ["a", "b"], "categoryId": "27", "defaultLanguage": "hi", "defaultAudioLanguage": "hi"}
    assert body["status"]["selfDeclaredMadeForKids"] is True and body["status"]["publishAt"] == "2099-12-22T12:30:00Z"


def test_no_edits_keeps_the_post_file_and_channel_defaults(env, yt):
    d = _folder(env)
    publish.send(publish.begin(d, "a", "2099-12-22T12:30:00Z"))
    snippet = yt.videos.return_value.insert.call_args.kwargs["body"]["snippet"]
    assert snippet["title"] == publish.read_post(d)["title"] and snippet["categoryId"] == publish.config("a")["category_id"]


def test_bad_edits_are_refused_before_anything_is_recorded(env):
    d = _folder(env)
    for bad in ({"title": "x" * 101}, {"title": ""}, {"description": "<b>hi</b>"}, {"tags": ["t" * 300, "u" * 300]}):
        with pytest.raises(ValueError):
            publish.begin(d, "a", "2099-12-22T12:30:00Z", None, "scheduled", bad)
    assert db.list_uploads() == []


def test_schedule_route_passes_edits_and_checks_their_shape(env, client, monkeypatch):
    monkeypatch.setattr(publish, "send", lambda upload_id: None)
    a = _done_job(env)
    post = lambda **body: client.post(f"/jobs/{a}/schedule", json=body)
    assert post(now="private", edits={"category_id": "abc"}).status_code == 422
    assert post(now="private", edits={"title": ""}).status_code == 422
    r = post(now="private", edits={"title": "Edited", "tags": ["x"]})
    assert r.status_code == 202 and json.loads(db.get_upload(r.json()["id"])["settings"]) == {"title": "Edited", "tags": ["x"]}


def _scheduled(env, yt, at="2099-12-22T12:30:00Z", name="j"):
    id_ = publish.begin(_folder(env, name), "a", at)
    publish.send(id_)
    return id_


def _on_youtube(yt, *videos):
    yt.videos.return_value.list.return_value.execute.return_value = {"items": list(videos)}


def test_reschedule_sends_the_whole_status_with_the_new_time(env, yt):
    id_ = _scheduled(env, yt)
    _on_youtube(yt, {"id": "vid123", "status": {"privacyStatus": "private", "publishAt": "2099-12-22T12:30:00Z", "license": "youtube", "embeddable": True,
                                                  "uploadStatus": "processed", "madeForKids": False, "selfDeclaredMadeForKids": False}})
    row = publish.reschedule(id_, "2100-01-05T09:00")
    body = yt.videos.return_value.update.call_args.kwargs
    assert body["part"] == "status"
    assert body["body"] == {"id": "vid123", "status": {"privacyStatus": "private", "publishAt": "2100-01-05T03:30:00Z", "license": "youtube", "embeddable": True, "selfDeclaredMadeForKids": False}}
    assert row["publish_at"] == "2100-01-05T03:30:00Z"


def test_reschedule_refuses_the_past_and_things_that_are_not_scheduled(env, yt):
    id_ = _scheduled(env, yt)
    with pytest.raises(ValueError, match="15 minutes"):
        publish.reschedule(id_, "2020-01-01T09:00")
    yt.videos.return_value.update.assert_not_called()
    other = publish.begin(_folder(env, "k"), "a", "2099-12-23T12:30:00Z")      # still uploading, no video yet
    with pytest.raises(ValueError, match="scheduled on YouTube"):
        publish.reschedule(other, "2100-01-05T09:00")


def test_a_scheduled_video_gets_a_new_thumbnail(env, client, yt):
    id_ = _scheduled(env, yt)
    url, put = f"/schedule/{id_}/thumbnail", yt.thumbnails.return_value.set
    assert client.post(url).status_code == 422 and not put.called  # nothing saved yet
    (env / "library" / "j" / "thumbnail.jpg").write_bytes(b"jpg")
    assert client.post(url).status_code == 200 and put.call_args.kwargs["videoId"] == "vid123"
    yt.videos.return_value.update.assert_not_called()  # the publish time is left alone
    put.return_value.execute.side_effect = RuntimeError("not verified")
    r = client.post(url)
    assert r.status_code == 502 and "not verified" in r.json()["detail"] and db.get_upload(id_)["status"] == "scheduled"
    db.update_upload(id_, mode="private")  # taken off the schedule
    assert client.post(url).status_code == 422


def test_cancel_schedule_keeps_the_video_private_and_leaves_the_calendar(env, yt):
    id_ = _scheduled(env, yt)
    _on_youtube(yt, {"id": "vid123", "status": {"privacyStatus": "private", "publishAt": "2099-12-22T12:30:00Z", "license": "youtube"}})
    row = publish.cancel_schedule(id_)
    assert yt.videos.return_value.update.call_args.kwargs["body"]["status"] == {"privacyStatus": "private", "license": "youtube"}   # no publishAt
    yt.videos.return_value.delete.assert_not_called()
    assert row["mode"] == "private" and db.scheduled_uploads() == []


def test_sync_makes_the_calendar_match_youtube(env, yt):
    kept, moved, gone, public, draft = (_scheduled(env, yt, f"2099-12-2{i}T12:30:00Z", f"j{i}") for i in range(2, 7))
    for n, id_ in enumerate((kept, moved, gone, public, draft)):
        db.update_upload(id_, video_id=f"v{n}")
    _on_youtube(yt,
                {"id": "v0", "status": {"privacyStatus": "private", "publishAt": "2099-12-22T12:30:00Z"}},
                {"id": "v1", "status": {"privacyStatus": "private", "publishAt": "2099-12-30T04:00:00.0Z"}},   # moved in Studio
                {"id": "v3", "status": {"privacyStatus": "public"}},
                {"id": "v4", "status": {"privacyStatus": "private"}})                                         # schedule removed in Studio; v2 is missing = deleted
    out = publish.sync()
    assert len(out["changed"]) == 4 and out["errors"] == []
    state = {u["id"]: (u["status"], u["mode"], u["publish_at"]) for u in db.list_uploads()}
    assert state[kept] == ("scheduled", "scheduled", "2099-12-22T12:30:00Z")
    assert state[moved] == ("scheduled", "scheduled", "2099-12-30T04:00:00Z")
    assert gone not in state
    assert state[public][0] == "published" and state[draft][1] == "private"
    assert [u["id"] for u in db.scheduled_uploads()] == [kept, moved]


def test_find_posted_marks_public_videos_by_file_size(env, yt, client):
    for name, size in (("hand", 11), ("draft", 12), ("twin1", 13), ("twin2", 13), ("studio", 14)):
        (_folder(env, name) / "final.mp4").write_bytes(b"x" * size)
        db.import_job("short", "a", f"library/{name}", {"imported": True}, 30)
    made_private = publish.begin(env / "library" / "studio", "a", "2026-12-20T12:00:00Z", mode="private")
    db.update_upload(made_private, video_id="v5", status="scheduled")
    video = lambda id_, size, privacy="public": {"id": id_, "snippet": {"publishedAt": "2026-12-21T12:30:07Z"}, "status": {"privacyStatus": privacy}, "fileDetails": {"fileSize": str(size)}}
    yt.channels.return_value.list.return_value.execute.return_value = {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]}
    yt.playlistItems.return_value.list.return_value.execute.return_value = {"items": [{"contentDetails": {"videoId": "v1"}}]}
    _on_youtube(yt, video("v1", 11), video("v2", 12, "private"), video("v3", 13), video("v4", 99), video("v5", 14))
    assert client.post("/jobs/posted").json() == {"added": 2, "errors": []}
    assert db.posted() == {"library/hand": "v1", "library/studio": "v5"}  # not the private one, the two equal files or the unknown video
    assert {j["job_dir"]: j["youtube"] for j in client.get("/jobs").json() if j["youtube"]} == {"library/hand": "https://www.youtube.com/watch?v=v1", "library/studio": "https://www.youtube.com/watch?v=v5"}
    assert publish.find_posted()["added"] == 0 and len(db.list_uploads()) == 2
    with pytest.raises(ValueError, match="already published"):
        publish.begin(env / "library" / "hand", "a", "2099-12-22T12:30:00Z")
    yt.channels.side_effect = RuntimeError("quota")
    assert "quota" in publish.find_posted()["errors"][0]


def test_to_post_mirrors_the_folder_and_keeps_public_videos(env, client):
    for name, size in (("one", 11), ("two", 12), ("other", 13)):
        (_folder(env, name) / "final.mp4").write_bytes(b"x" * size)
        db.import_job("short", "a", f"library/{name}", {"imported": True}, 30)
    shown = lambda: {j["job_dir"]: j["to_post"] for j in client.get("/jobs").json() if j["to_post"]}
    assert shown() == {}  # no _to-post folder
    (env / "library" / "_to-post").mkdir()
    (env / "library" / "_to-post" / "01 - First.mp4").write_bytes(b"x" * 11)
    (env / "library" / "_to-post" / "02 - Second.mp4").write_bytes(b"x" * 12)
    assert shown() == {"library/one": "01 - First", "library/two": "02 - Second"}
    db.add_posted({"id": 1, "job_dir": "library/one"}, "a", "v1", "2026-12-21T12:30:00Z")
    assert shown() == {"library/one": "01 - First", "library/two": "02 - Second"}  # still listed, now with its YouTube link
    assert [j["job_dir"] for j in client.get("/jobs").json() if j["to_post"] and j["youtube"]] == ["library/one"]


def test_sync_reports_a_channel_it_cannot_reach_and_changes_nothing(env, yt, monkeypatch):
    id_ = _scheduled(env, yt)
    monkeypatch.setattr(publish, "_service", lambda c: (_ for _ in ()).throw(FileNotFoundError("not signed in")))
    out = publish.sync()
    assert out["changed"] == [] and "not signed in" in out["errors"][0]
    assert db.get_upload(id_)["status"] == "scheduled"


def test_schedule_routes_move_cancel_and_sync(env, client, yt):
    id_ = _scheduled(env, yt)
    _on_youtube(yt, {"id": "vid123", "status": {"privacyStatus": "private", "publishAt": "2099-12-22T12:30:00Z"}})
    r = client.patch(f"/schedule/{id_}", json={"publish_at": "2100-01-05T09:00"})
    assert r.status_code == 200 and r.json()["publish_at"] == "2100-01-05T03:30:00Z" and r.json()["studio_url"].endswith("/vid123/edit")
    assert client.patch(f"/schedule/{id_}", json={"publish_at": "2020-01-01T09:00"}).status_code == 422
    assert client.post("/schedule/sync").json() == {"changed": ["j: moved to Tue 22 Dec 2099 18:00 IST on YouTube"], "errors": []}
    assert client.delete(f"/schedule/{id_}").json()["mode"] == "private"
    assert client.delete(f"/schedule/{id_}").status_code == 422                        # no longer scheduled
    yt.videos.return_value.update.side_effect = RuntimeError("quota")
    other = _scheduled(env, yt, "2099-12-25T12:30:00Z", "k")
    assert client.delete(f"/schedule/{other}").status_code == 502


def test_init_adds_the_mode_column_to_an_older_uploads_table(tmp_path, monkeypatch):
    import sqlite3
    old = tmp_path / "old.db"
    with sqlite3.connect(old) as conn:
        conn.execute("CREATE TABLE uploads (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, job_dir TEXT NOT NULL, channel TEXT NOT NULL, video_id TEXT, "
                     "publish_at TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('uploading', 'scheduled', 'published', 'failed')), error TEXT)")
        conn.execute("INSERT INTO uploads (job_dir, channel, publish_at, status) VALUES ('x', 'a', '2099-12-22T12:30:00Z', 'scheduled')")
    monkeypatch.setattr(db, "PATH", old)
    db.init()
    assert db.list_uploads()[0]["mode"] == "scheduled"


def test_an_older_sign_in_keeps_its_own_access(env, monkeypatch):
    from google.oauth2.credentials import Credentials
    old = publish.SCOPES[:2]
    token = env / ".secrets" / "tokens" / "a.json"
    token.write_text(json.dumps({"refresh_token": "r", "client_id": "c", "client_secret": "s", "scopes": old, "expiry": "2020-01-01T00:00:00Z"}), encoding="utf-8")
    asked = []

    def refresh(self, request):
        asked.append(self.scopes)
        self.token, self.expiry = "new", dt.datetime(2099, 1, 1)
    monkeypatch.setattr(Credentials, "refresh", refresh)
    monkeypatch.setattr("googleapiclient.discovery.build", lambda api, version, credentials: (api, version, credentials.scopes))
    assert publish._service(publish.config("a")) == ("youtube", "v3", old)
    assert asked == [old] and json.loads(token.read_text(encoding="utf-8"))["scopes"] == old
