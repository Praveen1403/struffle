"""Per scene: Pexels video -> Pollinations AI image -> none (Remotion draws a gradient)."""
import hashlib
import os
import re
import time
import shutil
import urllib.parse
from pathlib import Path

import httpx

CACHE = Path(__file__).resolve().parents[2] / "library" / "_cache"
STYLE = "still life or nature scenery, no people, soft warm natural light, calm, photographic, shallow depth of field, vertical 9:16, no text"
WIDE_STYLE = "natural light, photographic, no people, wide 16:9, no text"
SAFE = "family friendly, peaceful"


class RateLimited(Exception):
    pass


def _cached(key: str, ext: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    return CACHE / f"{hashlib.sha1(key.encode()).hexdigest()[:16]}{ext}"


def pick_pexels_file(videos: list[dict], min_s: float, used: set[int], wide: bool = False) -> tuple[int, str] | None:
    """Portrait (or wide) mp4 not used yet in this job: long enough first, then full 1080 wide, then smallest file."""
    best = None
    for v in videos:
        if v["id"] in used:
            continue
        for f in v.get("video_files", []):
            w, h = f.get("width") or 0, f.get("height") or 0
            if f.get("file_type") != "video/mp4" or h < 1080 or (h > w if wide else h < w):
                continue
            rank = (v.get("duration", 0) < min_s, w < 1080, h)
            if best is None or rank < best[0]:
                best = (rank, v["id"], f["link"])
    return (best[1], best[2]) if best else None


def pexels_video(query: str, min_s: float, used: set[int], dest_dir: Path, idx: int, wide: bool = False) -> Path | None:
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        return None
    for _ in range(13):  # the free tier is capped per hour; waiting beats watermarked AI images
        r = httpx.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "orientation": "landscape" if wide else "portrait", "size": "medium", "per_page": 15},
            headers={"Authorization": key}, timeout=30,
        )
        if r.status_code != 429:
            break
        print("pexels rate limited, retrying in 5 min", flush=True)
        time.sleep(300)
    else:
        raise RateLimited
    r.raise_for_status()
    picked = pick_pexels_file(r.json().get("videos", []), min_s, used, wide)
    if not picked:
        return None
    vid_id, link = picked
    used.add(vid_id)
    cached = _cached(link, ".mp4")
    if not cached.exists():
        with httpx.stream("GET", link, timeout=120, follow_redirects=True) as s:
            s.raise_for_status()
            with open(cached.with_suffix(".part"), "wb") as fh:
                for chunk in s.iter_bytes():
                    fh.write(chunk)
        cached.with_suffix(".part").rename(cached)
    out = dest_dir / f"scene_{idx:02d}.mp4"
    shutil.copy(cached, out)
    return out


def ai_image(prompt: str, dest_dir: Path, idx: int, wide: bool = False) -> Path | None:
    full = f"{' '.join(prompt.split())}, {WIDE_STYLE if wide else STYLE}, {SAFE}"
    w, h = (1920, 1080) if wide else (1080, 1920)
    cached = _cached(full, ".jpg")
    if not cached.exists():
        url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(full)
        for _ in range(4):
            try:
                r = httpx.get(url, params={"width": w, "height": h, "nologo": "true", "model": "flux"},
                              timeout=120, follow_redirects=True)
            except httpx.HTTPError:
                time.sleep(5)
                continue
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image") and len(r.content) > 5000:
                cached.write_bytes(r.content)
                break
            # shortcut: free tier is 1 image / 45 s per network; we just wait. Add a key if this gets too slow.
            m = re.search(r"Retry after (\d+)s", r.text)
            time.sleep(int(m.group(1)) + 2 if m else 47)
        else:
            return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"scene_{idx:02d}.jpg"
    shutil.copy(cached, out)
    return out


def fetch_scene_media(lines: list[dict], spans: list[tuple[int, int]], dest_dir: Path, log=print, wide: bool = False) -> list[dict]:
    """Return [{src (filename or ''), kind: video|image|none}] per line."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    used: set[int] = set()
    pexels_ok = True
    out = []
    for i, (line, (start, end)) in enumerate(zip(lines, spans)):
        path = None
        if pexels_ok:
            try:
                path = pexels_video(line["visual"], (end - start) / 1000 + 0.5, used, dest_dir, i, wide)
            except RateLimited:
                log("pexels rate limited, using AI images for the rest of this clip")
                pexels_ok = False
            except httpx.HTTPError as e:
                log(f"pexels failed for scene {i}: {e}")
        if path is None:
            path = ai_image(line.get("ai_prompt") or line["visual"], dest_dir, i, wide)
        if path is None:
            log(f"scene {i}: no media, using gradient")
        kind = "none" if path is None else ("video" if path.suffix == ".mp4" else "image")
        out.append({"src": path.name if path else "", "kind": kind})
    return out
