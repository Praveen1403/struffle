"""clipforge CLI: topic -> jobs/<slug>/<short-name>.mp4. Every step skips if its output already exists."""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import traceback
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
REMOTION = ROOT / "remotion"
PUBLIC = REMOTION / "public"
BGM_SRC = ROOT / "assets" / "bgm" / "ambient_lofi.wav"
MAX_AUDIO_S = {"tip": 37, "story": 47}

STYLES = {
    "warm": {"highlight": "#FFD66B", "animation": "pop", "hook": "classic", "accent": "#FFD66B"},
    "bold-yellow": {"highlight": "#FFD600", "animation": "pop", "hook": "yellow", "accent": "#FFD600"},
    "clean-white": {"highlight": "#BFF0D4", "animation": "word-highlight", "hook": "dark", "accent": "#BFF0D4"},
}

app = typer.Typer(add_completion=False, no_args_is_help=True)


def no_progress(stage: str, pct: int) -> None:
    """Default for the progress callback every template reports through."""


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.split(" #")[0].strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def slugify(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:60]


FILLER = set("why how what when the a an of in on to for and or is are be your you it its that this with at by from helps help first thing most really actually".split())


def short_name(topic: str, n: int = 5) -> str:
    """Filename stem from the topic's key words, e.g. 'drinking-glass-water-morning-wake'."""
    words = [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if w not in FILLER]
    return "-".join(words[:n]) or slugify(topic)[:40]


def read_topics(path: Path) -> list[str]:
    return [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.lstrip().startswith("#")]


def scene_spans(line_spans: list[list[int]], total_ms: int) -> list[tuple[int, int]]:
    """Contiguous scenes: each cut lands where the next line starts speaking; first starts at 0, last runs to the end."""
    starts = [0] + [s for s, _ in line_spans[1:]]
    return list(zip(starts, starts[1:] + [total_ms]))


def build_props(slug: str, script: dict, captions: list[dict], media: list[dict], line_spans, total_ms: int, style: str) -> dict:
    st = STYLES[style]
    fps = 30
    scenes = [
        {"src": f"jobs/{slug}/{m['src']}" if m["src"] else "", "kind": m["kind"], "startMs": a, "endMs": b}
        for m, (a, b) in zip(media, scene_spans(line_spans, total_ms))
    ]
    return {
        "fps": fps, "width": 1080, "height": 1920,
        "durationInFrames": int(total_ms / 1000 * fps) + 1,
        "voiceSrc": f"jobs/{slug}/voice.wav",
        "musicSrc": "bgm.wav" if (PUBLIC / "bgm.wav").exists() else None,
        "musicVolume": 0.12,
        "handle": os.getenv("CHANNEL_HANDLE", "@mychannel"),
        "accent": st["accent"],
        "hook": {"text": script["hook"],
                 "position": "top", "size": "M", "entranceAnimation": "spring",
                 "displayDurationSec": 2.5, "style": st["hook"]},
        "subtitles": {
            "captions": captions, "position": "middle",
            "style": {"fontFamily": "Montserrat", "fontSize": 84, "fontColor": "#FFFFFF", "highlightColor": st["highlight"],
                      "borderColor": "#000000", "borderWidth": 4, "bgColor": "#000000", "bgOpacity": 0, "animation": st["animation"]},
        },
        "scenes": scenes,
    }


def _rw(path: Path, data=None):
    if data is None:
        return json.loads(path.read_text())
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False))  # keeps Hindi readable for hand edits
    return data


def post_text(script: dict) -> str:
    """Three blocks, one per YouTube upload field."""
    return (f"TITLE\n{script['title']}\n\n"
            f"DESCRIPTION\n{script['caption']}\n\nSubscribe for more {os.getenv('CHANNEL_HANDLE', '@mychannel')}\n\n{' '.join(script['hashtags'])}\n\n"
            f"TAGS\n{', '.join(script['tags'])}\n")


def make_clip(topic: str, style: str = "warm", voice: str | None = None, log=print, job_dir: Path | None = None, progress=no_progress) -> Path:
    from clipforge.align import align
    from clipforge.script import write_script
    from clipforge.visuals import fetch_scene_media
    from clipforge.voice import duration_s, make_voice

    slug = slugify(topic)
    job, pub = job_dir or JOBS / slug, PUBLIC / "jobs" / slug
    job.mkdir(parents=True, exist_ok=True)
    pub.mkdir(parents=True, exist_ok=True)
    final = job / f"{short_name(topic)}.mp4"
    if final.exists():
        log(f"skip (done): {final}")
        progress("done", 100)
        return final
    if not (PUBLIC / "bgm.wav").exists() and BGM_SRC.exists():
        shutil.copy(BGM_SRC, PUBLIC / "bgm.wav")
    voice = voice or os.getenv("VOICE", "af_heart")

    script_f, spans_f, wav = job / "script.json", job / "spans.json", pub / "voice.wav"
    if not script_f.exists():
        log(f"[1/5] script: {topic}")
        progress("script", 0)
        _rw(script_f, write_script(topic))
    script = _rw(script_f)

    if not (spans_f.exists() and wav.exists()):
        log("[2/5] voice")
        progress("voice", 20)
        spans = make_voice([l["text"] for l in script["lines"]], wav, voice)
        limit = MAX_AUDIO_S[script["kind"]]
        if duration_s(wav) > limit:
            log(f"      voice {duration_s(wav):.1f}s > {limit}s, rewriting shorter")
            n = int(len(" ".join(l["text"] for l in script["lines"]).split()) * limit / duration_s(wav) * 0.92)
            script = _rw(script_f, write_script(topic, feedback=f"Keep it under {n} spoken words."))
            spans = make_voice([l["text"] for l in script["lines"]], wav, voice)
        _rw(spans_f, spans)
    spans = _rw(spans_f)
    total_ms = int(duration_s(wav) * 1000) + 300

    cap_f = job / "captions.json"
    if not cap_f.exists():
        log("[3/5] captions")
        progress("captions", 40)
        _rw(cap_f, align(wav))

    media_f = job / "media.json"
    if not media_f.exists():
        log("[4/5] visuals")
        progress("visuals", 60)
        _rw(media_f, fetch_scene_media(script["lines"], [tuple(s) for s in spans], pub, log))

    props = build_props(slug, script, _rw(cap_f), _rw(media_f), spans, total_ms, style)
    props_f = _rw(job / "props.json", props) and job / "props.json"
    log("[5/5] render")
    progress("render", 80)
    tmp = job / "render.mp4"
    subprocess.run(
        ["npx", "remotion", "render", "src/index.ts", "ClipVideo", str(tmp), f"--props={props_f}", "--log=error"],
        cwd=REMOTION, check=True,
    )
    tmp.rename(final)

    (job / "post.txt").write_text(post_text(script))
    index = JOBS / "index.md"
    if not index.exists():
        index.write_text("| title | kind | seconds | file |\n|---|---|---|---|\n")
    with index.open("a") as fh:
        fh.write(f"| {script['title']} | {script['kind']} | {total_ms / 1000:.1f} | {final.relative_to(ROOT)} |\n")
    # keep only what gets posted; working files are needed only to resume an unfinished clip
    for f in job.iterdir():
        if f not in (final, job / "post.txt", job / "script.json"):  # script.json stays so the API can edit and rerender
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    shutil.rmtree(pub, ignore_errors=True)
    log(f"done: {final}")
    progress("done", 100)
    return final


@app.command()
def make(topic: str, style: str = typer.Option("warm", help="|".join(STYLES)), voice: str = typer.Option(None, help="Kokoro voice")):
    """Make one clip from a topic."""
    load_env()
    from clipforge.templates import run
    run("short", {"topic": topic, "style": style, "voice": voice})


@app.command()
def paint(topic: str, images: list[Path] = typer.Argument(..., exists=True, dir_okay=False, help="painting image files, main one first"),
          minutes: float = typer.Option(8, min=0.5, max=15), voice: str = typer.Option("Amit", help="Amit|Kavya (natural, slow) or hm_omega|hm_psi|hf_alpha|hf_beta (robotic, fast)"),
          notes: Path = typer.Option(None, exists=True, dir_okay=False, help="text file of researched facts the script must stick to")):
    """Make one Hindi 16:9 painting explainer from a topic and your own image files."""
    load_env()
    from clipforge.templates import run
    run("painting-explainer", {"topic": topic, "images": images, "minutes": minutes, "voice": voice, "notes": notes})


@app.command()
def neural(episode: Path = typer.Argument(..., exists=True, dir_okay=False, help="storyboard file, e.g. my-series/season-1/ep01-the-fifth-lunchbox.md"),
           clips: list[Path] = typer.Argument(..., exists=True, dir_okay=False, help="your clips in order"),
           music: Path = typer.Option(None, exists=True, dir_okay=False, help="one track for the whole episode")):
    """Join My Series clips into one Short with captions, title card and music."""
    load_env()
    from clipforge.templates import run
    run("neural-episode", {"episode": episode, "clips": clips, "music": music})


@app.command()
def serve(port: int = 8765):
    """Start the local API and the job worker on 127.0.0.1 only."""
    load_env()
    import uvicorn
    from clipforge.api import app as api
    uvicorn.run(api, host="127.0.0.1", port=port)


@app.command()
def auth(channel: str):
    """Sign in to YouTube for one channel from channels.toml (opens your browser; saves a token in .secrets/)."""
    from clipforge import publish
    publish.auth(channel)


@app.command("publish")
def publish_cmd(job_dir: Path = typer.Argument(..., exists=True, file_okay=False, help="a finished job folder"),
                channel: str = typer.Option(..., help="a name from channels.toml"),
                at: str = typer.Option(None, help="publish time, ISO like 2026-12-25T18:00 (no offset = the channel's timezone)"),
                next_slot: bool = typer.Option(False, help="use the channel's next free slot")):
    """Upload a finished video as private and let YouTube publish it at the given time."""
    from clipforge import db, publish
    if bool(at) == next_slot:
        raise typer.BadParameter("give exactly one of --at or --next-slot")
    db.init()
    when = publish.parse_when(channel, at) if at else publish.next_free_slot(channel)
    print(f"{publish.find_video(job_dir).name} -> {channel}, publishes {publish.local_time(channel, when)} ({when})")
    up = publish.upload(job_dir, channel, when)
    if up["status"] == "failed":
        print(f"FAILED: {up['error']}")
        raise typer.Exit(1)
    print(f"{up['status']}: https://studio.youtube.com/video/{up['video_id']}/edit" + (f"\nnote: {up['error']}" if up["error"] else ""))


@app.command()
def batch(topics_file: Path = typer.Argument(ROOT / "topics.txt"), style: str = "warm", limit: int = 0):
    """Make a clip for every topic (skips # lines and finished clips). One failure never stops the batch."""
    load_env()
    topics = read_topics(topics_file)[: limit or None]
    failed = JOBS / "failed.txt"
    ok = bad = 0
    for i, topic in enumerate(topics, 1):
        print(f"\n=== {i}/{len(topics)} {topic}", flush=True)
        try:
            make_clip(topic, style)
            ok += 1
        except Exception:
            bad += 1
            with failed.open("a") as fh:
                fh.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} {topic}\n{traceback.format_exc(limit=3)}\n")
            print(f"FAILED: {topic} (see jobs/failed.txt)", flush=True)
    print(f"\nbatch finished: {ok} ok, {bad} failed")


@app.command()
def script(topic: str):
    """Print a script JSON only (fast check of the writing)."""
    load_env()
    from clipforge.script import word_count, write_script
    s = write_script(topic)
    print(json.dumps(s, indent=1))
    print(f"words: {word_count(s)}")


def is_duplicate(new: str, existing: list[str], threshold: float = 0.6) -> bool:
    words = lambda t: {w for w in re.findall(r"[a-z]+", t.lower()) if len(w) > 3}
    a = words(new)
    return any(a and len(a & (b := words(e))) / len(a | b) >= threshold for e in existing)


@app.command()
def ideas(n: int = 30, theme: str = typer.Option("", help="e.g. sleep, nature, kindness"),
          topics_file: Path = typer.Option(ROOT / "topics.txt")):
    """Generate new positive topics with Claude and append the non-duplicates to topics.txt."""
    load_env()
    from clipforge.script import SYSTEM, _claude
    existing = read_topics(topics_file) + [l.lstrip("# ").strip() for l in topics_file.read_text().splitlines() if l.startswith("#")]
    prompt = (f"List {n} new YouTube Shorts topics for this channel" + (f", all about {theme}" if theme else "") +
              ". Each is one plain line, 6-14 words, a small habit, natural connection or uplifting human truth. "
              "Avoid these existing ones:\n" + "\n".join(existing[-80:]))
    topics = _claude([{"role": "user", "content": prompt}], system=SYSTEM.split("VISUALS:")[0],
                     schema={"type": "object", "properties": {"topics": {"type": "array", "items": {"type": "string"}}}, "required": ["topics"]})["topics"]
    fresh = []
    for t in topics:
        t = t.strip().strip('"').rstrip(".")
        if t and not is_duplicate(t, existing + fresh):
            fresh.append(t)
    with topics_file.open("a") as fh:
        fh.write(f"\n# --- ideas {dt.date.today()}{' ' + theme if theme else ''} ---\n" + "\n".join(fresh) + "\n")
    print(f"added {len(fresh)} topics to {topics_file.name}")


if __name__ == "__main__":
    app()
