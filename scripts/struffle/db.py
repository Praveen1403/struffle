"""SQLite store for the job queue (jobs), YouTube uploads (uploads) and videos found by Scout (candidates)."""
import datetime as dt
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

PATH = Path(os.environ.get("STRUFFLE_DB") or Path(__file__).resolve().parents[2] / "struffle.db")  # the env var lets tests and scratch servers use another file

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  template TEXT NOT NULL,
  channel TEXT NOT NULL DEFAULT '',
  params_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
  stage TEXT,
  pct INTEGER NOT NULL DEFAULT 0,
  job_dir TEXT,
  error TEXT,
  duration_s REAL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uploads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER REFERENCES jobs(id),
  job_dir TEXT NOT NULL,
  channel TEXT NOT NULL,
  video_id TEXT,
  publish_at TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'scheduled',
  settings TEXT,
  status TEXT NOT NULL CHECK (status IN ('uploading', 'scheduled', 'published', 'failed')),
  error TEXT
);
CREATE TABLE IF NOT EXISTS candidates (
  video_id TEXT NOT NULL,
  channel TEXT NOT NULL,
  query TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  owner TEXT NOT NULL,
  published_at TEXT NOT NULL,
  views INTEGER NOT NULL,
  views_per_day INTEGER NOT NULL,
  rights TEXT NOT NULL CHECK (rights IN ('claimed', 'standard', 'cc-by')),
  verdict TEXT CHECK (verdict IN ('remake', 'skip')),
  reason TEXT,
  topic TEXT,
  fetched_at TEXT NOT NULL,
  PRIMARY KEY (video_id, channel)
);
"""
FIELDS = {"status", "stage", "pct", "job_dir", "error", "duration_s"}  # the only columns update() may set
UPLOAD_FIELDS = {"video_id", "status", "error", "mode", "publish_at"}  # mode: scheduled (private + publish time), private (no time) or public


@contextmanager
def _tx():
    """One short-lived connection per call, so the API threads and the worker never share one."""
    c = sqlite3.connect(PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _job(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    d["params"] = json.loads(d.pop("params_json"))
    return d


def init() -> None:
    with _tx() as c:
        c.execute("PRAGMA journal_mode=WAL")
        old = [r[1] for r in c.execute("PRAGMA table_info(uploads)")]
        if old and "job_dir" not in old:  # Phase 2 made this table before anything used it
            if c.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]:
                raise RuntimeError("uploads has an old layout and holds rows: migrate it by hand")
            c.execute("DROP TABLE uploads")
        c.executescript(SCHEMA)
        if "duration_s" not in [r[1] for r in c.execute("PRAGMA table_info(jobs)")]:  # added in Phase 4
            c.execute("ALTER TABLE jobs ADD COLUMN duration_s REAL")
        if "mode" not in [r[1] for r in c.execute("PRAGMA table_info(uploads)")]:  # added with the upload-now buttons
            c.execute("ALTER TABLE uploads ADD COLUMN mode TEXT NOT NULL DEFAULT 'scheduled'")
        if "settings" not in [r[1] for r in c.execute("PRAGMA table_info(uploads)")]:  # edits made in the upload window (JSON)
            c.execute("ALTER TABLE uploads ADD COLUMN settings TEXT")


def add_job(template: str, channel: str, params: dict, slug: str) -> int:
    """Queue a job; its folder is library/api/<id>-<slug>, set in the same transaction so the worker never sees it empty."""
    now = _now()
    with _tx() as c:
        job_id = c.execute("INSERT INTO jobs (template, channel, params_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                           (template, channel, json.dumps(params, ensure_ascii=False), now, now)).lastrowid
        c.execute("UPDATE jobs SET job_dir = ? WHERE id = ?", (f"library/api/{job_id}-{slug}", job_id))
    return job_id


def get(job_id: int) -> dict | None:
    with _tx() as c:
        return _job(c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())


def list_jobs() -> list[dict]:
    with _tx() as c:
        return [_job(r) for r in c.execute("SELECT * FROM jobs ORDER BY id DESC")]


def claim_next() -> dict | None:
    """Oldest queued job becomes running, in one statement."""
    with _tx() as c:
        return _job(c.execute("UPDATE jobs SET status = 'running', updated_at = ? WHERE id = "
                              "(SELECT id FROM jobs WHERE status = 'queued' ORDER BY id LIMIT 1) RETURNING *", (_now(),)).fetchone())


def update(job_id: int, **fields) -> None:
    if not fields.keys() <= FIELDS:
        raise ValueError(f"cannot set {set(fields) - FIELDS}")
    sets = ", ".join(f"{k} = ?" for k in fields)
    with _tx() as c:
        c.execute(f"UPDATE jobs SET {sets}, updated_at = ? WHERE id = ?", (*fields.values(), _now(), job_id))


def requeue_running() -> None:
    """A job left 'running' means the server stopped mid-job: run it again."""
    with _tx() as c:
        c.execute("UPDATE jobs SET status = 'queued', stage = NULL, pct = 0, updated_at = ? WHERE status = 'running'", (_now(),))


def delete_if_queued(job_id: int) -> bool:
    with _tx() as c:
        return c.execute("DELETE FROM jobs WHERE id = ? AND status = 'queued'", (job_id,)).rowcount == 1


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def add_upload(job_dir: str, channel: str, publish_at: str, job_id: int | None = None, mode: str = "scheduled", settings: str | None = None) -> int:
    """publish_at is UTC like 2026-12-22T12:30:00Z, so plain string comparison orders it (for private and public uploads it is the upload time)."""
    with _tx() as c:
        return c.execute("INSERT INTO uploads (job_id, job_dir, channel, publish_at, mode, settings, status) VALUES (?, ?, ?, ?, ?, ?, 'uploading')",
                         (job_id, job_dir, channel, publish_at, mode, settings)).lastrowid


def get_upload(upload_id: int) -> dict | None:
    with _tx() as c:
        row = c.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    return dict(row) if row else None


def update_upload(upload_id: int, **fields) -> None:
    if not fields.keys() <= UPLOAD_FIELDS:
        raise ValueError(f"cannot set {set(fields) - UPLOAD_FIELDS}")
    sets = ", ".join(f"{k} = ?" for k in fields)
    with _tx() as c:
        c.execute(f"UPDATE uploads SET {sets} WHERE id = ?", (*fields.values(), upload_id))


def scheduled_uploads() -> list[dict]:
    """Uploads that should be waiting on YouTube for their publish time."""
    with _tx() as c:
        return [dict(r) for r in c.execute("SELECT * FROM uploads WHERE mode = 'scheduled' AND status = 'scheduled' AND video_id IS NOT NULL ORDER BY id")]


def delete_upload(upload_id: int) -> None:
    with _tx() as c:
        c.execute("DELETE FROM uploads WHERE id = ?", (upload_id,))


def upload_for(job_dir: str, channel: str) -> dict | None:
    """The latest upload of this folder to this channel that did not fail."""
    with _tx() as c:
        row = c.execute("SELECT * FROM uploads WHERE job_dir = ? AND channel = ? AND status != 'failed' ORDER BY id DESC LIMIT 1",
                        (job_dir, channel)).fetchone()
    return dict(row) if row else None


def add_posted(job: dict, channel: str, video_id: str, published_at: str) -> bool:
    """Record a video that went public outside the app; False if that video is already recorded."""
    with _tx() as c:
        return c.execute("INSERT INTO uploads (job_id, job_dir, channel, video_id, publish_at, mode, status) SELECT ?, ?, ?, ?, ?, 'public', 'published' "
                         "WHERE NOT EXISTS (SELECT 1 FROM uploads WHERE video_id = ?)", (job["id"], job["job_dir"], channel, video_id, published_at, video_id)).rowcount == 1


def posted() -> dict[str, str]:
    """Folder -> YouTube video id, for every video that is public."""
    with _tx() as c:
        return dict(c.execute("SELECT job_dir, video_id FROM uploads WHERE video_id IS NOT NULL AND (status = 'published' OR "
                              "(status = 'scheduled' AND mode = 'scheduled' AND publish_at <= ?)) ORDER BY id", (_utc_now(),)).fetchall())


def taken_slots(channel: str) -> set[str]:
    with _tx() as c:
        return {r[0] for r in c.execute("SELECT publish_at FROM uploads WHERE channel = ? AND mode = 'scheduled' AND status IN ('uploading', 'scheduled')", (channel,))}


def list_uploads(start: str | None = None, end: str | None = None) -> list[dict]:
    """Uploads with publish_at in [start, end), oldest first. Scheduled ones whose time has passed show as published."""
    # shortcut: assumes YouTube published on time and the video was not changed in Studio; check videos.list if that ever matters
    with _tx() as c:
        c.execute("UPDATE uploads SET status = 'published' WHERE status = 'scheduled' AND mode = 'scheduled' AND publish_at <= ?", (_utc_now(),))
        rows = c.execute("SELECT * FROM uploads WHERE publish_at >= ? AND publish_at < ? ORDER BY publish_at, id",
                         (start or "", end or "9999")).fetchall()
    return [dict(r) for r in rows]


def known_job_dirs() -> set[str]:
    with _tx() as c:
        return {r[0] for r in c.execute("SELECT job_dir FROM jobs WHERE job_dir IS NOT NULL")}


def import_job(template: str, channel: str, job_dir: str, params: dict, duration_s: float | None, made: str | None = None) -> int:
    """A finished folder made outside the app (CLI): record it as a done job; `made` (local ISO time of the video file) is its date."""
    now = _now()
    with _tx() as c:
        return c.execute("INSERT INTO jobs (template, channel, params_json, status, stage, pct, job_dir, duration_s, created_at, updated_at) "
                         "VALUES (?, ?, ?, 'done', 'done', 100, ?, ?, ?, ?)",
                         (template, channel, json.dumps(params), job_dir, duration_s, made or now, now)).lastrowid


def save_candidates(rows: list[dict]) -> None:
    """Add found videos; one that is already here gets fresh numbers and keeps its verdict."""
    with _tx() as c:
        c.executemany("INSERT INTO candidates (video_id, channel, query, title, url, owner, published_at, views, views_per_day, rights, fetched_at) "
                      "VALUES (:video_id, :channel, :query, :title, :url, :owner, :published_at, :views, :views_per_day, :rights, :fetched_at) "
                      "ON CONFLICT (video_id, channel) DO UPDATE SET query = excluded.query, title = excluded.title, owner = excluded.owner, "
                      "views = excluded.views, views_per_day = excluded.views_per_day, rights = excluded.rights, fetched_at = excluded.fetched_at", rows)


def list_candidates(channel: str) -> list[dict]:
    with _tx() as c:
        return [dict(r) for r in c.execute("SELECT * FROM candidates WHERE channel = ? ORDER BY views_per_day DESC", (channel,))]


def get_candidate(video_id: str, channel: str) -> dict | None:
    with _tx() as c:
        row = c.execute("SELECT * FROM candidates WHERE video_id = ? AND channel = ?", (video_id, channel)).fetchone()
    return dict(row) if row else None


def judge_candidate(video_id: str, channel: str, verdict: str, reason: str, topic: str) -> None:
    with _tx() as c:
        c.execute("UPDATE candidates SET verdict = ?, reason = ?, topic = ? WHERE video_id = ? AND channel = ?", (verdict, reason, topic, video_id, channel))


def delete_old_candidates(before: str) -> None:
    with _tx() as c:
        c.execute("DELETE FROM candidates WHERE fetched_at < ?", (before,))
