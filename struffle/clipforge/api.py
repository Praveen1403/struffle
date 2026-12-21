"""Localhost API: queue jobs, stream progress, edit scripts, take uploads, serve finished files."""
import asyncio
import datetime as dt
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field

from clipforge import db, make, publish, templates, worker
from clipforge.make import JOBS, ROOT, _rw, slugify
from clipforge.neural import seconds

MB = 1024 * 1024
# shortcut: type is judged by file extension only, no content sniffing; add it if files ever come from other people
UPLOAD_MB = {".jpg": 50, ".jpeg": 50, ".png": 50, ".webp": 50, ".mp4": 500, ".mov": 500, ".m4v": 500,
             ".wav": 100, ".mp3": 100, ".m4a": 100, ".txt": 1, ".md": 1}


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    worker.start()
    yield


app = FastAPI(title="struffle", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])  # blocks DNS-rebinding from web pages


class NewJob(BaseModel):
    template: str
    channel: str = Field("", pattern=r"^[a-z0-9-]{0,40}$")
    params: dict = {}


class UploadEdits(BaseModel):
    """Anything changed in the upload window; left out means the post file and channel default."""
    title: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=5000)
    tags: list[str] | None = Field(None, max_length=60)
    category_id: str | None = Field(None, pattern=r"^\d{1,3}$")
    language: str | None = Field(None, pattern=r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$")
    made_for_kids: bool | None = None


class Schedule(BaseModel):
    channel: str = Field("", pattern=r"^[a-z0-9-]{0,40}$")  # empty = the job's own channel
    publish_at: str | None = None
    next_slot: bool = False
    now: Literal["private", "public"] | None = None  # upload right away: private with no time, or public
    confirm: bool = False  # must be true for now="public"
    edits: UploadEdits | None = None


class Lines(BaseModel):
    lines: list[str]


def _existing(job_id: int) -> dict:
    job = db.get(job_id)
    if job is None:
        raise HTTPException(404, "no such job")
    return job


def _videos(job: dict) -> list[Path]:
    return [f for f in sorted((ROOT / job["job_dir"]).glob("*.mp4")) if f.name != "render.mp4"]


def _title(job: dict, done: bool) -> str:
    if done:
        try:
            return publish.read_post(ROOT / job["job_dir"])["title"]
        except (FileNotFoundError, ValueError):
            pass
    p = job["params"]
    return p.get("topic") or Path(p.get("episode", "")).stem or job["template"]


def _view(job: dict) -> dict:
    videos = _videos(job) if job["status"] == "done" else []
    return {**job, "video": f"/files/{videos[0].relative_to(JOBS)}" if videos else None,
            "poster": f"/jobs/{job['id']}/poster" if videos else None,
            "title": _title(job, bool(videos)), "imported": bool(job["params"].get("imported"))}


def _clean_params(template: str, params: dict) -> dict:
    """Check the inputs, keep only the known ones, and turn file paths into absolute paths inside the allowed folders."""
    try:
        templates.check(template, params)
    except ValueError as e:
        raise HTTPException(422, str(e))
    inputs = templates.TEMPLATES[template]["inputs"]
    allowed = [(JOBS / "_uploads").resolve(), (ROOT / "paintings").resolve(), (ROOT / "my-series").resolve()]
    clean = {k: params[k] for k in inputs if params.get(k) not in (None, "", [])}
    for key, value in clean.items():
        if inputs[key]["type"] not in ("file", "images", "clips"):
            continue
        paths = [(ROOT / p).resolve() for p in (value if isinstance(value, list) else [value])]
        for p in paths:
            if not (p.is_file() and any(p.is_relative_to(a) for a in allowed)):
                raise HTTPException(422, f"{key}: {p.name} must be a file from jobs/_uploads, paintings or my-series")
        clean[key] = [str(p) for p in paths] if isinstance(value, list) else str(paths[0])
    return clean


@app.get("/templates")
def list_templates():
    return [{"name": n, **{k: v for k, v in t.items() if k != "run"}} for n, t in templates.TEMPLATES.items()]


@app.post("/jobs", status_code=201)
def create_job(body: NewJob):
    params = _clean_params(body.template, body.params)
    slug = slugify(params.get("topic", "")) or slugify(Path(params.get("episode", "")).stem) or body.template
    return _view(db.get(db.add_job(body.template, body.channel, params, slug[:40])))


@app.get("/jobs")
def list_jobs():
    return [_view(j) for j in db.list_jobs()]


@app.get("/jobs/{job_id}")
def get_job(job: dict = Depends(_existing)):
    return _view(job)


@app.delete("/jobs/{job_id}")
def delete_job(job: dict = Depends(_existing)):
    if not db.delete_if_queued(job["id"]):
        raise HTTPException(409, "only a queued job can be deleted")
    return {"deleted": job["id"]}


@app.get("/jobs/{job_id}/events", response_class=EventSourceResponse)
async def job_events(job: dict = Depends(_existing)):
    """Send status, stage and pct whenever they change; ends when the job is done or failed."""
    last = None
    while True:
        now = db.get(job["id"])
        if now is None:
            return
        state = {k: now[k] for k in ("status", "stage", "pct", "error")}
        if state != last:
            yield state
            last = state
        if now["status"] in ("done", "failed"):
            return
        await asyncio.sleep(0.5)


def _script_file(job: dict) -> Path:
    name = templates.TEMPLATES[job["template"]]["script_file"]
    if not name:
        raise HTTPException(404, "this template has no script to edit")
    f = ROOT / job["job_dir"] / name
    if not f.exists():
        raise HTTPException(404, "the script is not written yet")
    return f


@app.get("/jobs/{job_id}/script")
def get_script(job: dict = Depends(_existing)):
    return _rw(_script_file(job))


@app.put("/jobs/{job_id}/script")
def put_script(body: Lines, job: dict = Depends(_existing)):
    """Replace the text of every line (same number of lines). Rerender to hear and see the change."""
    if job["status"] == "running":
        raise HTTPException(409, "the job is running")
    f = _script_file(job)
    script = _rw(f)
    if len(body.lines) != len(script["lines"]) or not all(t.strip() for t in body.lines):
        raise HTTPException(422, f"send {len(script['lines'])} non-empty lines")
    for line, text in zip(script["lines"], body.lines):
        line["text"] = text.strip()
    return _rw(f, script)


@app.post("/jobs/{job_id}/rerender")
def rerender(job: dict = Depends(_existing)):
    """Move the finished video to jobs/_previous (never deleted) and queue the job again."""
    if job["status"] not in ("done", "failed"):
        raise HTTPException(409, "only a finished or failed job can be rerendered")
    if job["params"].get("imported"):
        raise HTTPException(409, "this video was made outside the app, so its inputs are unknown: it cannot be rerendered")
    keep = JOBS / "_previous"
    keep.mkdir(exist_ok=True)
    for v in _videos(job):
        shutil.move(v, keep / f"{job['id']}-{v.stem}-{dt.datetime.now():%Y%m%d-%H%M%S}.mp4")
    db.update(job["id"], status="queued", stage=None, pct=0, error=None)
    return _view(db.get(job["id"]))


@app.post("/uploads", status_code=201)
async def upload(request: Request, name: str):
    """Raw request body (Content-Type: application/octet-stream) saved to jobs/_uploads/. Returns the path to use in params."""
    if request.headers.get("content-type") != "application/octet-stream":  # not a form type, so a web page cannot send it cross-site
        raise HTTPException(415, "send the file as the raw body with Content-Type: application/octet-stream")
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)
    ext = Path(clean).suffix.lower()
    if ext not in UPLOAD_MB:
        raise HTTPException(415, f"allowed types: {', '.join(UPLOAD_MB)}")
    limit = UPLOAD_MB[ext] * MB
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, f"{ext} files can be at most {UPLOAD_MB[ext]} MB")
    size = 0
    with tempfile.NamedTemporaryFile() as tmp:  # system temp, so a rejected upload leaves nothing in jobs/
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, f"{ext} files can be at most {UPLOAD_MB[ext]} MB")
            tmp.write(chunk)
        tmp.flush()
        if size == 0:
            raise HTTPException(422, "empty file")
        dest = JOBS / "_uploads" / f"{secrets.token_hex(4)}-{clean}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tmp.name, dest)
    return {"path": str(dest.relative_to(ROOT)), "size": size}


VOICES = {"english": ["af_heart", "am_michael", "bf_emma"], "hindi": ["Amit", "Kavya", "hm_omega", "hm_psi", "hf_alpha", "hf_beta"]}
_auth_state: dict[str, dict] = {}  # channel -> {"running": bool, "error": str | None}


@app.get("/jobs/{job_id}/post")
def get_post(job: dict = Depends(_existing)):
    folder = ROOT / job["job_dir"]
    try:
        return {**publish.read_post(folder), "facts": publish.read_facts(folder)}
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e))


@app.get("/jobs/{job_id}/poster")
def get_poster(job: dict = Depends(_existing)):
    """A painting's thumbnail.jpg, else one frame of the video (cached in jobs/_posters/)."""
    thumb = ROOT / job["job_dir"] / "thumbnail.jpg"
    if thumb.exists():
        return FileResponse(thumb)
    videos = _videos(job)
    if not videos:
        raise HTTPException(404, "no video yet")
    out = JOBS / "_posters" / f"{job['id']}-{int(videos[0].stat().st_mtime)}.jpg"
    if not out.exists():
        out.parent.mkdir(exist_ok=True)
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", str(videos[0]), "-frames:v", "1", "-vf", "scale=480:-2", str(out)], check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            raise HTTPException(404, "could not make a poster")
    return FileResponse(out)


@app.post("/jobs/{job_id}/open")
def open_folder(job: dict = Depends(_existing)):
    folder = (ROOT / job["job_dir"]).resolve()
    if not (folder.is_dir() and folder.is_relative_to(JOBS.resolve())):
        raise HTTPException(404, "no such folder")
    subprocess.run(["open", str(folder)], check=True)  # macOS: shows it in Finder
    return {"opened": str(folder.relative_to(ROOT))}


@app.get("/jobs/{job_id}/look")
def get_look(style: str = "warm", job: dict = Depends(_existing)):
    """Props for the Remotion Player: hook, captions and style over a plain background. Word timing is approximate (350 ms a word)."""
    script = _rw(_script_file(job))
    words, spans, t = [], [], 0
    for line in script["lines"]:
        tokens, start = line["text"].split(), t
        words += [{"text": w, "startMs": start + i * 350, "endMs": start + (i + 1) * 350} for i, w in enumerate(tokens)]
        t = start + len(tokens) * 350
        spans.append([start, t])
        t += 180
    if job["template"] == "short":
        if style not in make.STYLES:
            raise HTTPException(422, f"style must be one of {', '.join(make.STYLES)}")
        props = make.build_props("preview", script, words, [{"src": "", "kind": "none"}] * len(spans), spans, t + 300, style)
    else:
        from clipforge import painting  # heavy import (voice model libraries), so only when needed
        names = ["x"] * (1 + max(l["image"] for l in script["lines"]))
        props = painting.build_props("preview", script, names, [1.0] * len(names), spans, t + 300)
        props["scenes"] = [{"src": "", "kind": "none", "startMs": s["startMs"], "endMs": s["endMs"]} for s in props["scenes"]]
    return {**props, "voiceSrc": "", "musicSrc": None}


@app.post("/jobs/import")
def import_jobs():
    """Record finished CLI folders (an mp4 plus post.txt or upload.txt) as done jobs. Safe to run twice."""
    known = db.known_job_dirs()
    candidates = [(d, "short", "my-channel") for d in sorted(JOBS.iterdir()) if d.is_dir() and d.name not in ("api", "hindi", "neural") and not d.name.startswith("_")]
    candidates += [(d, "painting-explainer", "my-paintings") for d in sorted((JOBS / "hindi").glob("*")) if d.is_dir()]
    candidates += [(d, "neural-episode", "my-series") for d in sorted((JOBS / "neural").glob("*")) if d.is_dir()]
    added = 0
    for folder, template, channel in candidates:
        rel = str(folder.relative_to(ROOT))
        videos = [f for f in folder.glob("*.mp4") if f.name != "render.mp4"]
        if rel in known or not videos or not ((folder / "post.txt").exists() or (folder / "upload.txt").exists()):
            continue
        try:
            length = seconds(videos[0])
        except Exception:
            length = None
        made = dt.datetime.fromtimestamp(videos[0].stat().st_mtime).isoformat(timespec="seconds")
        db.import_job(template, channel, rel, {"imported": True}, length, made)
        added += 1
    return {"added": added}


@app.get("/ideas")
def get_ideas():
    f = ROOT / "topics.txt"
    return {"topics": make.read_topics(f) if f.exists() else []}


class IdeasRequest(BaseModel):
    n: int = Field(30, ge=1, le=60)
    theme: str = Field("", max_length=60)


@app.post("/ideas/generate")
def generate_ideas(body: IdeasRequest):
    """Ask Claude for new topics and append the non-duplicates to topics.txt (uses your Claude quota)."""
    f = ROOT / "topics.txt"
    before = len(make.read_topics(f))
    try:
        make.ideas(body.n, body.theme, f)
    except Exception as e:
        raise HTTPException(502, f"could not generate ideas: {str(e)[-300:]}")
    return {"added": len(make.read_topics(f)) - before}


@app.get("/channels")
def list_channels():
    try:
        channels = publish.load_channels()
    except ValueError as e:
        raise HTTPException(500, str(e))
    keep = ("handle", "timezone", "category_id", "made_for_kids", "language", "slots")
    return [{"name": n, **{k: c[k] for k in keep}, "signed_in": (ROOT / c["token"]).exists(),
             "auth": _auth_state.get(n, {"running": False, "error": None})} for n, c in channels.items()]


def _sign_in(name: str) -> None:
    try:
        publish.auth(name, log=print)
        _auth_state[name] = {"running": False, "error": None}
    except Exception as e:
        _auth_state[name] = {"running": False, "error": str(e)[-300:]}


@app.post("/channels/{name}/auth", status_code=202)
def connect_channel(name: str, tasks: BackgroundTasks):
    """Start the Google sign-in: opens your browser on this Mac and waits for you to approve."""
    try:
        publish.config(name)
    except ValueError as e:
        raise HTTPException(404, str(e))
    if _auth_state.get(name, {}).get("running"):
        raise HTTPException(409, "sign-in is already waiting for your browser")
    _auth_state[name] = {"running": True, "error": None}
    tasks.add_task(_sign_in, name)
    return {"started": name}


@app.get("/settings")
def get_settings():
    """Which things are set up, as yes or no. Never a value."""
    from clipforge.align import WHISPER_MODEL
    return {"keys": {"PEXELS_API_KEY": bool(os.getenv("PEXELS_API_KEY")), "claude_cli": bool(shutil.which("claude")),
                     "google_client_file": publish.SECRET.exists(), "whisper_model": WHISPER_MODEL.exists()},
            "voices": VOICES}


@app.get("/files/{path:path}")
def files(path: str):
    """Read-only access to everything under jobs/ (FileResponse handles Range, so video seeking works)."""
    f = (JOBS / path).resolve()
    if not (f.is_file() and f.is_relative_to(JOBS.resolve())):
        raise HTTPException(404)
    return FileResponse(f)


@app.post("/jobs/{job_id}/schedule", status_code=202)
def schedule(body: Schedule, tasks: BackgroundTasks, job: dict = Depends(_existing)):
    """Upload a finished job to YouTube: private with publishAt (publish_at or next_slot), or right away (now: private, or public with confirm). Returns the upload row; the upload itself runs in the background."""
    if job["status"] != "done":
        raise HTTPException(409, "only a finished job can be scheduled")
    name = body.channel or job["channel"]
    if not name:
        raise HTTPException(422, "pick a channel")
    if [bool(body.publish_at), body.next_slot, bool(body.now)].count(True) != 1:
        raise HTTPException(422, "send one of publish_at, next_slot or now")
    if body.now == "public" and not body.confirm:
        raise HTTPException(422, 'a public upload needs "confirm": true')
    try:
        if body.now:
            when = publish._utc(dt.datetime.now(dt.timezone.utc))
        else:
            when = publish.parse_when(name, body.publish_at) if body.publish_at else publish.next_free_slot(name)
        upload_id = publish.begin(ROOT / job["job_dir"], name, when, job["id"], body.now or "scheduled", body.edits.model_dump(exclude_none=True) if body.edits else None)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(422, str(e))
    tasks.add_task(publish.send, upload_id)
    return db.get_upload(upload_id)


def _utc_bound(text: str | None) -> str | None:
    if text is None:
        return None
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        raise HTTPException(422, f"{text!r} is not an ISO date or time")
    return publish._utc(when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc))  # no offset = UTC


@app.get("/schedule")
def get_schedule(start: str | None = Query(None, alias="from"), to: str | None = None):
    """Uploads whose publish time is in [from, to), as ISO dates or times (no offset = UTC)."""
    rows = db.list_uploads(_utc_bound(start), _utc_bound(to))
    return [_upload_view(r) for r in rows]


def _upload_view(r: dict) -> dict:
    return {**r, "studio_url": f"https://studio.youtube.com/video/{r['video_id']}/edit" if r["video_id"] else None}


def _youtube(fn, *args):
    try:
        return fn(*args)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(422, str(e))
    except Exception as e:  # Google API or network error
        raise HTTPException(502, f"YouTube said: {e}"[:400])


class NewTime(BaseModel):
    publish_at: str


@app.post("/schedule/sync")
def sync_schedule():
    """Ask YouTube about every scheduled upload and update the Calendar to match."""
    return _youtube(publish.sync)


@app.patch("/schedule/{upload_id}")
def move_upload(upload_id: int, body: NewTime):
    """Change the publish time of a scheduled upload (on YouTube too)."""
    return _upload_view(_youtube(publish.reschedule, upload_id, body.publish_at))


@app.delete("/schedule/{upload_id}")
def cancel_upload(upload_id: int):
    """Take a video off the schedule. It is NOT deleted: it stays private on YouTube."""
    return _upload_view(_youtube(publish.cancel_schedule, upload_id))


# the UI (built with `npm run build` in ui/) comes last so every route above wins over it
if (ROOT / "remotion" / "public").is_dir():
    app.mount("/media", StaticFiles(directory=ROOT / "remotion" / "public"), name="media")  # fonts for the Player preview
if (ROOT / "ui" / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "ui" / "dist", html=True), name="ui")
