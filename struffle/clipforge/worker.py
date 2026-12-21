"""One background thread runs queued jobs one at a time and records stage, result and error."""
import threading
import time
import traceback
from pathlib import Path

from clipforge import db, publish, templates
from clipforge.make import ROOT
from clipforge.neural import seconds


def _length(job_dir: Path) -> float | None:
    try:
        return seconds(publish.find_video(job_dir))
    except Exception:  # no video or no ffprobe: the card just shows no length
        return None


def run_next() -> bool:
    """Run the oldest queued job. False when there is none. A failing job is recorded and never raises."""
    job = db.claim_next()
    if job is None:
        return False
    try:
        folder = ROOT / job["job_dir"]
        templates.run(job["template"], job["params"], folder, lambda stage, pct: db.update(job["id"], stage=stage, pct=pct))
        db.update(job["id"], status="done", stage="done", pct=100, duration_s=_length(folder))
    except Exception as e:
        db.update(job["id"], status="failed", error=f"{type(e).__name__}: {e}"[-500:])
    return True


def _loop() -> None:
    while True:
        try:
            if not run_next():
                time.sleep(1)
        except Exception:  # the database itself failed: report it and keep the worker alive
            traceback.print_exc()
            time.sleep(5)


def start() -> threading.Thread:
    db.requeue_running()
    t = threading.Thread(target=_loop, daemon=True, name="worker")
    t.start()
    return t
