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

from clipforge import db
from clipforge.make import ROOT

CHANNELS = ROOT / "channels.toml"
SECRET = ROOT / ".secrets" / "client_secret.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl"]
REQUIRED = ("handle", "token", "timezone", "category_id", "made_for_kids", "language", "slots")
MIN_LEAD = dt.timedelta(minutes=15)  # YouTube wants publishAt in the future; leave room for the upload itself
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAYS = "|".join(WEEKDAYS)
SLOT = re.compile(rf"^(daily|(?:{DAYS})(?:,(?:{DAYS}))*) ([01]\d|2[0-3]):[0-5]\d$")
HEADER = re.compile(r"^(?:=== (.+?) ===|(TITLE|DESCRIPTION|TAGS))$", re.M)  # upload.txt uses === X ===, post.txt plain words
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi"}


def load_channels() -> dict:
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
    client = json.loads(SECRET.read_text())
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
    with os.fdopen(os.open(token, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
        fh.write(creds.to_json())
    log(f"signed in as {title} ({handle}); token saved for {name}")


def _service(c: dict):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token = ROOT / c["token"]
    creds = Credentials.from_authorized_user_file(str(token), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
        token.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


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
        return str(job_dir.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(job_dir.resolve())


def begin(job_dir: Path, name: str, publish_at: str, job_id: int | None = None, mode: str = "scheduled") -> int:
    """Check everything that can be checked offline, then record an 'uploading' row. Nothing is sent yet."""
    c = config(name)
    find_video(job_dir)
    read_post(job_dir)
    if not (ROOT / c["token"]).exists():
        raise FileNotFoundError(f"not signed in for {name}: run `clipforge auth {name}`")
    old = db.upload_for(_rel(job_dir), name)
    if old:
        raise ValueError(f"already {old['status']} on {name} for {old['publish_at']} (upload {old['id']}); check YouTube Studio before sending it again")
    return db.add_upload(_rel(job_dir), name, publish_at, job_id, mode)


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


def send(upload_id: int, log=print) -> None:
    """Upload the video (private with publishAt, private with no time, or public, by the row's mode), then its thumbnail and captions. Records scheduled, published or failed; only Ctrl-C re-raises."""
    from googleapiclient.http import MediaFileUpload

    up = db.get_upload(upload_id)
    c, job_dir, notes = config(up["channel"]), ROOT / up["job_dir"], []
    try:
        yt, post, video = _service(c), read_post(job_dir), find_video(job_dir)
        body = {
            "snippet": {"title": post["title"], "description": post["description"], "tags": post["tags"], "categoryId": c["category_id"],
                        "defaultLanguage": c["language"], "defaultAudioLanguage": c["language"]},
            "status": {"privacyStatus": "public" if up["mode"] == "public" else "private", "selfDeclaredMadeForKids": c["made_for_kids"]},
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
                _wait_processed(yt, video_id)
                yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumb), mimetype="image/jpeg")).execute()
            except Exception as e:
                notes.append(f"thumbnail: {e}")
        if srt.exists():
            try:
                snippet = {"videoId": video_id, "language": c["language"], "name": LANGUAGE_NAMES.get(c["language"], c["language"])}
                yt.captions().insert(part="snippet", body={"snippet": snippet}, media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")).execute()
            except Exception as e:
                notes.append(f"captions: {e}")
        db.update_upload(upload_id, status="published" if mode == "public" else "scheduled", error="; ".join(notes)[-500:] or None)
    except BaseException as e:
        db.update_upload(upload_id, status="failed", error=f"{type(e).__name__}: {e}"[-500:])
        if not isinstance(e, Exception):
            raise


def upload(job_dir: Path, name: str, publish_at: str, log=print) -> dict:
    upload_id = begin(job_dir, name, publish_at)
    send(upload_id, log)
    return db.get_upload(upload_id)
