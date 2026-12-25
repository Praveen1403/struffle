"""Send finished videos to YouTube as private with publishAt (YouTube publishes them), and find free schedule slots."""
import datetime as dt
import json
import os
import re
import time
import tomllib
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from struffle import db
from struffle.make import ROOT

CHANNELS = ROOT / "channels.toml"
SECRET = ROOT / ".secrets" / "client_secret.json"
ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/youtube.readonly", ANALYTICS]  # the last two are for Strategist
REQUIRED = ("handle", "token", "timezone", "category_id", "made_for_kids", "language", "slots")
MIN_LEAD = dt.timedelta(minutes=15)  # YouTube wants publishAt in the future; leave room for the upload itself
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAYS = "|".join(WEEKDAYS)
SLOT = re.compile(rf"^(daily|(?:{DAYS})(?:,(?:{DAYS}))*) ([01]\d|2[0-3]):[0-5]\d$")
HEADER = re.compile(r"^(?:=== (.+?) ===|(TITLE|DESCRIPTION|TAGS))$", re.M)  # upload.txt uses === X ===, post.txt plain words
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi"}


def load_channels() -> dict:
    if not CHANNELS.exists():
        return {}
    data = tomllib.loads(CHANNELS.read_text(encoding="utf-8"))
    for name, c in data.items():
        missing = [k for k in REQUIRED if k not in c]
        if missing:
            raise ValueError(f"channels.toml [{name}] is missing: {', '.join(missing)}")
        if not isinstance(c["made_for_kids"], bool):
            raise ValueError(f"channels.toml [{name}] made_for_kids must be true or false")
        bad = [s for s in c["slots"] if not SLOT.match(s)]
        if bad:
            raise ValueError(f"channels.toml [{name}] bad slot {bad[0]!r}, use 'daily 18:00' or 'mon,thu 18:00'")
    return data


def channel_for(template: str) -> str:
    """The channel whose `templates` list names this template, else the first channel. Empty when there are none."""
    channels = load_channels()
    return next((n for n, c in channels.items() if template in c.get("templates", [])), next(iter(channels), ""))


def config(name: str) -> dict:
    channels = load_channels()
    if name not in channels:
        raise ValueError(f"unknown channel {name!r}, use one of {', '.join(channels)}")
    return channels[name]


def _utc(when: dt.datetime) -> str:
    return when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_time(name: str, utc: str) -> str:
    return dt.datetime.fromisoformat(utc).astimezone(ZoneInfo(config(name)["timezone"])).strftime("%a %d %b %Y %H:%M %Z")


def _wait_for_callback(redirect: str, timeout: float = 300) -> str:
    """Serve the one registered redirect address until Google sends the browser back; returns the full callback URL."""
    u, got = urlparse(redirect), {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if urlparse(self.path).path != u.path:
                self.send_error(404)
                return
            got["url"] = f"{u.scheme}://{u.netloc}{self.path}"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Signed in. You can close this tab and go back to the terminal.")

        def log_message(self, *args):
            pass

    server = HTTPServer((u.hostname, u.port), Handler)
    server.timeout = 2
    end = time.monotonic() + timeout
    try:
        while "url" not in got and time.monotonic() < end:
            server.handle_request()
    finally:
        server.server_close()
    if "url" not in got:
        raise TimeoutError("no sign-in came back within 5 minutes")
    return got["url"]


def auth(name: str, log=print) -> None:
    """Sign in for one channel and save its token. The token is only saved if the signed-in channel matches the handle."""
    from google_auth_oauthlib.flow import Flow
    from googleapiclient.discovery import build

    c = config(name)
    client = json.loads(SECRET.read_text(encoding="utf-8"))
    redirect = client[next(iter(client))]["redirect_uris"][0]
    u = urlparse(redirect)
    # shortcut: uses the client's first registered redirect address and needs it to be http://localhost:<port>/...; add a Desktop client if that changes
    if u.hostname not in ("localhost", "127.0.0.1") or not u.port:
        raise ValueError(f"the client's first redirect address must be http://localhost:<port>/..., not {redirect}")
    flow = Flow.from_client_secrets_file(str(SECRET), SCOPES, redirect_uri=redirect)
    url, _ = flow.authorization_url(access_type="offline", prompt="consent")
    log(f"Opening your browser to sign in for '{name}'. If it does not open, visit:\n{url}")
    webbrowser.open(url)
    callback = _wait_for_callback(redirect)
    flow.fetch_token(authorization_response=callback.replace("http", "https", 1))  # oauthlib refuses plain http; run_local_server does the same
    creds = flow.credentials
    me = build("youtube", "v3", credentials=creds).channels().list(part="snippet", mine=True).execute().get("items", [])
    if not me:
        raise RuntimeError("that Google account has no YouTube channel")
    title, handle = me[0]["snippet"]["title"], me[0]["snippet"].get("customUrl", "")
    if c["handle"] and handle.lower() != c["handle"].lower():
        raise RuntimeError(f"signed in as {title} ({handle}) but {name} expects {c['handle']}: token not saved")
    token = ROOT / c["token"]
    token.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(token, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        fh.write(creds.to_json())
    log(f"signed in as {title} ({handle}); token saved for {name}")


def _service(c: dict, api: str = "youtube", version: str = "v3"):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token = ROOT / c["token"]
    creds = Credentials.from_authorized_user_file(str(token))  # keeps the access it was given: asking for new SCOPES here would break older sign-ins
    if not creds.valid:
        creds.refresh(Request())
        token.write_text(creds.to_json(), encoding="utf-8")
    return build(api, version, credentials=creds)


def find_video(job_dir: Path) -> Path:
    videos = [f for f in sorted(job_dir.glob("*.mp4")) if f.name != "render.mp4"]
    if not videos:
        raise FileNotFoundError(f"no finished video in {job_dir}")
    return videos[0]


def read_post(job_dir: Path) -> dict:
    """Title, description and tags from upload.txt (paintings) or post.txt (everything else)."""
    f = next((job_dir / n for n in ("upload.txt", "post.txt") if (job_dir / n).exists()), None)
    if f is None:
        raise FileNotFoundError(f"no upload.txt or post.txt in {job_dir}")
    text = f.read_text(encoding="utf-8")
    heads, parts = list(HEADER.finditer(text)), {}
    for h, nxt in zip(heads, heads[1:] + [None]):
        parts.setdefault((h.group(1) or h.group(2)).split()[0].upper(), text[h.end(): nxt.start() if nxt else len(text)].strip())
    title, description = parts.get("TITLE", ""), parts.get("DESCRIPTION", "")
    if not title or not 0 < len(title) <= 100:
        raise ValueError(f"{f.name}: the title must be 1-100 characters (it is {len(title)})")
    if len(description.encode()) > 5000:
        raise ValueError(f"{f.name}: the description is over 5000 bytes")
    return {"title": title, "description": description, "tags": [t.strip() for t in parts.get("TAGS", "").split(",") if t.strip()]}


def _settings(job_dir: Path, c: dict, edits: dict | None = None) -> dict:
    """What goes to YouTube: the post file and the channel defaults, with any edits from the upload window on top."""
    s = {**read_post(job_dir), "category_id": c["category_id"], "language": c["language"], "made_for_kids": c["made_for_kids"], **(edits or {})}
    if not 0 < len(s["title"]) <= 100:
        raise ValueError(f"the title must be 1-100 characters (it is {len(s['title'])})")
    if len(s["description"].encode()) > 5000:
        raise ValueError("the description is over 5000 bytes")
    if sum(len(t) + 1 for t in s["tags"]) > 500:
        raise ValueError("the tags are over 500 characters together")
    if re.search(r"[<>]", s["title"] + s["description"]):
        raise ValueError("the title and description cannot contain < or >")
    return s


def read_facts(job_dir: Path) -> list[str]:
    """The 'check these facts' list from a painting's upload.txt (empty for everything else)."""
    f = job_dir / "upload.txt"
    m = re.search(r"^=== CHECK THESE FACTS[^\n]*===\n(.*)\Z", f.read_text(encoding="utf-8"), re.M | re.S) if f.exists() else None
    facts = [l[2:].strip() for l in m.group(1).splitlines() if l.startswith("- ")] if m else []
    return [x for x in facts if x != "none listed"]


def parse_when(name: str, text: str, now: dt.datetime | None = None) -> str:
    """ISO time (no offset = the channel's timezone) -> UTC string, at least 15 minutes ahead."""
    when = dt.datetime.fromisoformat(text)
    if when.tzinfo is None:
        when = when.replace(tzinfo=ZoneInfo(config(name)["timezone"]))
    if when < (now or dt.datetime.now(dt.timezone.utc)) + MIN_LEAD:
        raise ValueError("the publish time must be at least 15 minutes from now")
    return _utc(when)


def next_free_slot(name: str, now: dt.datetime | None = None) -> str:
    """The next slot from the channel's `slots` that is in the future and has no upload on it (UTC string)."""
    c = config(name)
    tz, now, taken = ZoneInfo(c["timezone"]), now or dt.datetime.now(dt.timezone.utc), db.taken_slots(name)
    day = now.astimezone(tz).date()
    for _ in range(400):
        times = []
        for slot in c["slots"]:
            days, hhmm = slot.rsplit(" ", 1)
            if days == "daily" or WEEKDAYS[day.weekday()] in days.split(","):
                hour, minute = map(int, hhmm.split(":"))
                times.append(dt.datetime.combine(day, dt.time(hour, minute), tzinfo=tz))
        for at in sorted(times):
            if at >= now + MIN_LEAD and _utc(at) not in taken:
                return _utc(at)
        day += dt.timedelta(days=1)
    raise ValueError(f"no free slot for {name} in the next year")


def _rel(job_dir: Path) -> str:
    try:
        return job_dir.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(job_dir.resolve())


def begin(job_dir: Path, name: str, publish_at: str, job_id: int | None = None, mode: str = "scheduled", edits: dict | None = None) -> int:
    """Check everything that can be checked offline, then record an 'uploading' row. Nothing is sent yet."""
    c = config(name)
    find_video(job_dir)
    _settings(job_dir, c, edits)
    if not (ROOT / c["token"]).exists():
        raise FileNotFoundError(f"not signed in for {name}: run `struffle auth {name}`")
    old = db.upload_for(_rel(job_dir), name)
    if old:
        raise ValueError(f"already {old['status']} on {name} for {old['publish_at']} (upload {old['id']}); check YouTube Studio before sending it again")
    return db.add_upload(_rel(job_dir), name, publish_at, job_id, mode, json.dumps(edits) if edits else None)


def _wait_processed(yt, video_id: str, timeout: float = 300) -> None:
    """For Shorts, YouTube may ignore a thumbnail set before processing has finished."""
    end = time.monotonic() + timeout
    while True:
        status = yt.videos().list(part="processingDetails", id=video_id).execute()["items"][0]["processingDetails"]["processingStatus"]
        if status == "succeeded":
            return
        if status in ("failed", "terminated"):
            raise RuntimeError(f"YouTube processing {status}")
        if time.monotonic() > end:
            raise TimeoutError("YouTube is still processing the video")
        time.sleep(10)


def _put_thumbnail(yt, video_id: str, thumb: Path) -> None:
    from googleapiclient.http import MediaFileUpload

    _wait_processed(yt, video_id)
    yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumb), mimetype="image/jpeg")).execute()


def send(upload_id: int, log=print) -> None:
    """Upload the video (private with publishAt, private with no time, or public, by the row's mode), then its thumbnail and captions. Records scheduled, published or failed; only Ctrl-C re-raises."""
    from googleapiclient.http import MediaFileUpload

    up = db.get_upload(upload_id)
    c, job_dir, notes = config(up["channel"]), ROOT / up["job_dir"], []
    try:
        yt, post, video = _service(c), _settings(job_dir, c, json.loads(up["settings"] or "null")), find_video(job_dir)
        body = {
            "snippet": {"title": post["title"], "description": post["description"], "tags": post["tags"], "categoryId": post["category_id"],
                        "defaultLanguage": post["language"], "defaultAudioLanguage": post["language"]},
            "status": {"privacyStatus": "public" if up["mode"] == "public" else "private", "selfDeclaredMadeForKids": post["made_for_kids"]},
        }
        if up["mode"] == "scheduled":
            body["status"]["publishAt"] = up["publish_at"]
        request = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True))
        response = None
        while response is None:
            progress, response = request.next_chunk(num_retries=3)
            if progress:
                log(f"uploading {progress.progress():.0%}")
        video_id = response["id"]
        db.update_upload(upload_id, video_id=video_id)
        mode = up["mode"]
        if mode == "public" and response.get("status", {}).get("privacyStatus", "public") != "public":  # unverified Google projects are locked to private
            mode = "private"
            db.update_upload(upload_id, mode=mode)
            notes.append("YouTube kept this video private (the Google project is unverified): publish it in Studio")
        thumb, srt = job_dir / "thumbnail.jpg", job_dir / "captions.srt"
        if thumb.exists():
            try:
                _put_thumbnail(yt, video_id, thumb)
            except Exception as e:
                notes.append(f"thumbnail: {e}")
        if srt.exists():
            try:
                snippet = {"videoId": video_id, "language": post["language"], "name": LANGUAGE_NAMES.get(post["language"], post["language"])}
                yt.captions().insert(part="snippet", body={"snippet": snippet}, media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")).execute()
            except Exception as e:
                notes.append(f"captions: {e}")
        db.update_upload(upload_id, status="published" if mode == "public" else "scheduled", error="; ".join(notes)[-500:] or None)
    except BaseException as e:
        db.update_upload(upload_id, status="failed", error=f"{type(e).__name__}: {e}"[-500:])
        if not isinstance(e, Exception):
            raise


STATUS_FIELDS = ("privacyStatus", "publishAt", "license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")  # the writable ones


def _set_status(yt, video_id: str, change: dict) -> None:
    """videos.update replaces the whole status part, so send back what YouTube has now with the change on top."""
    items = yt.videos().list(part="status", id=video_id).execute().get("items", [])
    if not items:
        raise ValueError("this video is no longer on YouTube")
    status = {k: v for k, v in items[0]["status"].items() if k in STATUS_FIELDS and k != "publishAt"}
    yt.videos().update(part="status", body={"id": video_id, "status": {**status, **change}}).execute()


def _scheduled(upload_id: int) -> dict:
    up = db.get_upload(upload_id)
    if not up or up["mode"] != "scheduled" or up["status"] != "scheduled" or not up["video_id"]:
        raise ValueError("only a video that is scheduled on YouTube can be changed here")
    return up


def reschedule(upload_id: int, text: str) -> dict:
    """Move a scheduled video to a new time (no offset = the channel's timezone, at least 15 minutes ahead)."""
    up = _scheduled(upload_id)
    when = parse_when(up["channel"], text)
    _set_status(_service(config(up["channel"])), up["video_id"], {"privacyStatus": "private", "publishAt": when})
    db.update_upload(upload_id, publish_at=when)
    return db.get_upload(upload_id)


def send_thumbnail(upload_id: int) -> dict:
    """Send the video's thumbnail.jpg for a video that is already scheduled on YouTube."""
    up = _scheduled(upload_id)
    thumb = ROOT / up["job_dir"] / "thumbnail.jpg"
    if not thumb.exists():
        raise ValueError("this video has no thumbnail to send")
    _put_thumbnail(_service(config(up["channel"])), up["video_id"], thumb)
    return up


def cancel_schedule(upload_id: int) -> dict:
    """Clear the publish time. The video stays on YouTube as a private video (never deleted) and leaves the Calendar."""
    up = _scheduled(upload_id)
    _set_status(_service(config(up["channel"])), up["video_id"], {"privacyStatus": "private"})
    db.update_upload(upload_id, mode="private")
    return db.get_upload(upload_id)


def sync() -> dict:
    """Make the app agree with YouTube for every scheduled upload: deleted there -> dropped, new time -> updated, unscheduled or already public -> no longer scheduled."""
    changed, errors, by_channel = [], [], {}
    for u in db.scheduled_uploads():
        by_channel.setdefault(u["channel"], []).append(u)
    for name, rows in by_channel.items():
        try:
            yt, found = _service(config(name)), {}
            for i in range(0, len(rows), 50):
                ids = ",".join(r["video_id"] for r in rows[i:i + 50])
                found.update({v["id"]: v["status"] for v in yt.videos().list(part="status", id=ids, maxResults=50).execute().get("items", [])})
        except Exception as e:  # not signed in, network, quota: say so and leave this channel as it is
            errors.append(f"{name}: {e}"[:300])
            continue
        for u in rows:
            st, label = found.get(u["video_id"]), u["job_dir"].split("/")[-1]
            if st is None:
                db.delete_upload(u["id"])
                changed.append(f"{label}: deleted on YouTube, so it left the Calendar")
            elif st.get("privacyStatus") != "private":
                db.update_upload(u["id"], status="published")
                changed.append(f"{label}: already {st.get('privacyStatus')} on YouTube")
            elif not st.get("publishAt"):
                db.update_upload(u["id"], mode="private")
                changed.append(f"{label}: no publish time on YouTube, so it left the Calendar")
            elif (at := _utc(dt.datetime.fromisoformat(st["publishAt"].replace("Z", "+00:00")))) != u["publish_at"]:
                db.update_upload(u["id"], publish_at=at)
                changed.append(f"{label}: moved to {local_time(name, at)} on YouTube")
    return {"changed": changed, "errors": errors}


def find_posted() -> dict:
    """Mark finished videos that are public on YouTube, also ones uploaded by hand. The file size tells which is which: titles and file names get changed."""
    # shortcut: looks at each channel's 50 newest videos; page through playlistItems if older hand uploads ever matter
    sizes, added, errors = {}, 0, []
    for job in db.list_jobs():
        if job["status"] == "done" and job["job_dir"]:
            for f in (ROOT / job["job_dir"]).glob("*.mp4"):
                sizes.setdefault(f.stat().st_size, {})[job["id"]] = job
    for name, c in load_channels().items():
        if not (ROOT / c["token"]).exists():
            continue
        try:
            yt = _service(c)
            mine = yt.channels().list(part="contentDetails", mine=True).execute().get("items", [])
            if not mine:
                continue
            newest = yt.playlistItems().list(part="contentDetails", playlistId=mine[0]["contentDetails"]["relatedPlaylists"]["uploads"], maxResults=50).execute().get("items", [])
            ids = ",".join(i["contentDetails"]["videoId"] for i in newest)
            videos = yt.videos().list(part="snippet,status,fileDetails", id=ids).execute().get("items", []) if ids else []
        except Exception as e:  # network, quota, expired sign-in: say so and go on with the other channels
            errors.append(f"{name}: {e}"[:300])
            continue
        known = {u["video_id"]: u for u in db.list_uploads()}
        for v in videos:
            if v["status"]["privacyStatus"] != "public":
                continue
            if up := known.get(v["id"]):
                if up["status"] != "published":  # uploaded here as private, made public in Studio
                    db.update_upload(up["id"], status="published", mode="public")
                    added += 1
                continue
            same = list(sizes.get(int(v.get("fileDetails", {}).get("fileSize") or 0), {}).values())
            if len(same) == 1:
                added += db.add_posted(same[0], name, v["id"], _utc(dt.datetime.fromisoformat(v["snippet"]["publishedAt"])))
    return {"added": added, "errors": errors}


def upload(job_dir: Path, name: str, publish_at: str, log=print) -> dict:
    upload_id = begin(job_dir, name, publish_at)
    send(upload_id, log)
    return db.get_upload(upload_id)
