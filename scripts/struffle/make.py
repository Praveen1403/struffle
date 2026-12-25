"""struffle CLI: topic -> library/<slug>/<short-name>.mp4. Every step skips if its output already exists."""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parents[2]
JOBS = ROOT / "library"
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


@app.callback()
def main():
    """Topic in, finished video out."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # a Windows console may not know every letter; that must not stop a video


def run_node(*args, **kw) -> None:
    """Run npm or npx. On Windows these are .cmd files, which only start by their full name."""
    subprocess.run([shutil.which(args[0]) or args[0], *map(str, args[1:])], check=True, **kw)


def no_progress(stage: str, pct: int) -> None:
    """Default for the progress callback every template reports through."""


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.split(" #")[0].strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def save_env(changes: dict[str, str]) -> None:
    """Set values in .env (an empty value removes the line) and use them right away. Other lines and comments stay."""
    for k, v in changes.items():
        if re.search(r"[\x00-\x1f\x7f]| #", v):
            raise ValueError(f"{k} cannot hold line breaks or ' #'")
    env = (ROOT / ".env").resolve()
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    lines = [l for l in lines if l.split("=", 1)[0].strip() not in changes] + [f"{k}={v}" for k, v in changes.items() if v]
    tmp = env.with_name(".env.tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:  # keys inside: only you can read it
        fh.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, env)  # all or nothing, so a crash never leaves half a file
    for k, v in changes.items():
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


def slugify(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:60]


FILLER = set("why how what when the a an of in on to for and or is are be your you it its that this with at by from helps help first thing most really actually".split())


def short_name(topic: str, n: int = 5) -> str:
    """Filename stem from the topic's key words, e.g. 'drinking-glass-water-morning-wake'."""
    words = [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if w not in FILLER]
    return "-".join(words[:n]) or slugify(topic)[:40]


def read_topics(path: Path) -> list[str]:
    return [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")]


def known_topics(path: Path) -> list[str]:
    """Every topic in the file, also the ones marked done with #, to check new ones against."""
    if not path.exists():
        return []
    return read_topics(path) + [l.lstrip("# ").strip() for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("#")]


def add_topic(path: Path, topic: str) -> bool:
    """Append one topic unless the file already has it."""
    if topic in known_topics(path):
        return False
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    with path.open("a", encoding="utf-8") as fh:
        fh.write(("\n" if text and not text.endswith("\n") else "") + topic + "\n")
    return True


def scene_spans(line_spans: list[list[int]], total_ms: int) -> list[tuple[int, int]]:
    """Contiguous scenes: each cut lands where the next line starts speaking; first starts at 0, last runs to the end."""
    starts = [0] + [s for s, _ in line_spans[1:]]
    return list(zip(starts, starts[1:] + [total_ms]))


def build_props(slug: str, script: dict, captions: list[dict], media: list[dict], line_spans, total_ms: int, style: str, wide: bool = False) -> dict:
    st = STYLES[style]
    fps = 30
    scenes = [
        {"src": f"jobs/{slug}/{m['src']}" if m["src"] else "", "kind": m["kind"], "startMs": a, "endMs": b}
        for m, (a, b) in zip(media, scene_spans(line_spans, total_ms))
    ]
    return {
        "fps": fps, "width": 1920 if wide else 1080, "height": 1080 if wide else 1920,
        "durationInFrames": int(total_ms / 1000 * fps) + 1,
        "voiceSrc": f"jobs/{slug}/voice.wav",
        "musicSrc": "bgm.wav" if (PUBLIC / "bgm.wav").exists() else None,
        "musicVolume": 0.12,
        "handle": os.getenv("CHANNEL_HANDLE", ""),
        "accent": st["accent"],
        "hook": {"text": script["hook"],
                 "position": "top", "size": "M", "entranceAnimation": "spring",
                 "displayDurationSec": 2.5, "style": st["hook"]},
        "subtitles": {
            "captions": captions, "position": "bottom" if wide else "middle",
            "style": {"fontFamily": "Montserrat", "fontSize": 58 if wide else 84, "fontColor": "#FFFFFF", "highlightColor": st["highlight"],
                      "borderColor": "#000000", "borderWidth": 4, "bgColor": "#000000", "bgOpacity": 0, "animation": st["animation"]},
        },
        "scenes": scenes,
    }


def _rw(path: Path, data=None):
    if data is None:
        return json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")  # keeps Hindi readable for hand edits
    return data


def post_text(script: dict) -> str:
    """Three blocks, one per YouTube upload field."""
    handle = os.getenv("CHANNEL_HANDLE", "")
    return (f"TITLE\n{script['title']}\n\n"
            f"DESCRIPTION\n{script['caption']}\n\n" + (f"Subscribe for more {handle}\n\n" if handle else "") + f"{' '.join(script['hashtags'])}\n\n"
            f"TAGS\n{', '.join(script['tags'])}\n")


def make_clip(topic: str, style: str = "warm", voice: str | None = None, log=print, job_dir: Path | None = None, progress=no_progress,
              minutes: float | None = None) -> Path:
    """A Short, or with minutes a landscape (16:9) video of about that length."""
    from struffle.align import align
    from struffle.script import write_script
    from struffle.visuals import fetch_scene_media
    from struffle.voice import duration_s, make_voice

    slug = slugify(topic) or f"video-{hashlib.sha1(topic.encode()).hexdigest()[:6]}"  # never empty: the clean-up below would then empty library/ itself
    job = job_dir or (JOBS / "landscape" / slug if minutes else JOBS / slug)
    pub = PUBLIC / "jobs" / (f"landscape-{slug}" if minutes else slug)
    job.mkdir(parents=True, exist_ok=True)
    pub.mkdir(parents=True, exist_ok=True)
    final = job / f"{short_name(topic) or slug}.mp4"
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
        _rw(script_f, write_script(topic, minutes=minutes))
    script = _rw(script_f)

    if not (spans_f.exists() and wav.exists()):
        log("[2/5] voice")
        progress("voice", 20)
        spans = make_voice([l["text"] for l in script["lines"]], wav, voice)
        limit = MAX_AUDIO_S[script["kind"]]
        if not minutes and duration_s(wav) > limit:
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
        _rw(media_f, fetch_scene_media(script["lines"], [tuple(s) for s in spans], pub, log, wide=bool(minutes)))

    props = build_props(pub.name, script, _rw(cap_f), _rw(media_f), spans, total_ms, style, wide=bool(minutes))
    props_f = _rw(job / "props.json", props) and job / "props.json"
    log("[5/5] render")
    progress("render", 80)
    tmp = job / "render.mp4"
    run_node("npx", "remotion", "render", "src/index.ts", "ClipVideo", tmp, f"--props={props_f}", "--log=error", cwd=REMOTION)
    tmp.rename(final)

    (job / "post.txt").write_text(post_text(script), encoding="utf-8")
    index = JOBS / "index.md"
    if not index.exists():
        index.write_text("| title | kind | seconds | file |\n|---|---|---|---|\n", encoding="utf-8")
    with index.open("a", encoding="utf-8") as fh:
        fh.write(f"| {script['title']} | {script['kind']} | {total_ms / 1000:.1f} | {final.relative_to(ROOT).as_posix()} |\n")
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
    from struffle.templates import run
    run("short", {"topic": topic, "style": style, "voice": voice})


@app.command()
def landscape(topic: str, minutes: float = typer.Option(3, min=1, max=10), style: str = typer.Option("warm", help="|".join(STYLES)), voice: str = typer.Option(None, help="Kokoro voice")):
    """Make one 16:9 video of a few minutes from any topic."""
    load_env()
    from struffle.templates import run
    run("landscape", {"topic": topic, "minutes": minutes, "style": style, "voice": voice})


@app.command()
def paint(topic: str, images: list[Path] = typer.Argument(..., exists=True, dir_okay=False, help="painting image files, main one first"),
          minutes: float = typer.Option(8, min=0.5, max=15), voice: str = typer.Option(None, help="Amit|Kavya (natural, slow, needs voice-lab) or hm_omega|hm_psi|hf_alpha|hf_beta (robotic, fast)"),
          notes: Path = typer.Option(None, exists=True, dir_okay=False, help="text file of researched facts the script must stick to")):
    """Make one Hindi 16:9 painting explainer from a topic and your own image files."""
    load_env()
    from struffle.templates import run
    run("painting-explainer", {"topic": topic, "images": images, "minutes": minutes, "voice": voice, "notes": notes})


@app.command()
def episode(storyboard: Path = typer.Argument(..., exists=True, dir_okay=False, help="storyboard file, e.g. episodes/my-series/ep01-the-paper-boat.md"),
            clips: list[Path] = typer.Argument(..., exists=True, dir_okay=False, help="your clips in order"),
            music: Path = typer.Option(None, exists=True, dir_okay=False, help="one track for the whole episode")):
    """Join your own clips into one episode of a series, with captions, title card and music."""
    load_env()
    from struffle.templates import run
    run("episode", {"episode": storyboard, "clips": clips, "music": music})


@app.command("setup")
def setup_cmd():
    """Check the tools, download the voice and caption models, and build the UI. Safe to rerun."""
    load_env()
    from struffle import setup
    raise typer.Exit(0 if setup.run() else 1)


@app.command()
def serve(port: int = 8765):
    """Start the local API and the job worker on 127.0.0.1 only."""
    load_env()
    import uvicorn
    from struffle.api import app as api
    uvicorn.run(api, host="127.0.0.1", port=port)


@app.command()
def auth(channel: str):
    """Sign in to YouTube for one channel from channels.toml (opens your browser; saves a token in .secrets/)."""
    from struffle import publish
    publish.auth(channel)


@app.command("publish")
def publish_cmd(job_dir: Path = typer.Argument(..., exists=True, file_okay=False, help="a finished job folder"),
                channel: str = typer.Option(..., help="a name from channels.toml"),
                at: str = typer.Option(None, help="publish time, ISO like 2026-12-25T18:00 (no offset = the channel's timezone)"),
                next_slot: bool = typer.Option(False, help="use the channel's next free slot")):
    """Upload a finished video as private and let YouTube publish it at the given time."""
    from struffle import db, publish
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
def batch(topics_file: Path = typer.Argument(ROOT / "topics.txt", exists=True, dir_okay=False), style: str = "warm", limit: int = 0):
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
            with failed.open("a", encoding="utf-8") as fh:
                fh.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} {topic}\n{traceback.format_exc(limit=3)}\n")
            print(f"FAILED: {topic} (see library/failed.txt)", flush=True)
    print(f"\nbatch finished: {ok} ok, {bad} failed")


@app.command()
def script(topic: str):
    """Print a script JSON only (fast check of the writing)."""
    load_env()
    from struffle.script import word_count, write_script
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
    """Generate new topics with your AI and append the non-duplicates to topics.txt."""
    load_env()
    write_ideas(n, theme, topics_file)


def write_ideas(n: int, theme: str, topics_file: Path, context: str = "") -> tuple[str, list[str]]:
    """Ask for topics and save the new ones. With context (how the channel's videos did) the AI also says what the best ones share."""
    from struffle.llm import ask
    from struffle.script import system_prompt
    topics_file.touch()  # the first ideas on a new install
    existing = known_topics(topics_file)
    prompt = (f"List {n} new YouTube Shorts topics for this channel" + (f", all about {theme}" if theme else "") +
              ". Each is one plain line, 6-14 words, one clear idea that fits the channel." +
              ("\nAvoid these existing ones:\n" + "\n".join(existing[-80:]) if existing else "") +
              (f"\n\n{context}\n\npattern: 1 to 3 plain sentences on what the best videos share that the worst do not." if context else ""))
    schema = {"type": "object", "properties": {"topics": {"type": "array", "items": {"type": "string"}}}, "required": ["topics"]}
    if context:
        schema = {**schema, "properties": {"pattern": {"type": "string"}, **schema["properties"]}, "required": ["pattern", "topics"]}
    res = ask([{"role": "user", "content": prompt}], system_prompt().split("VISUALS:")[0], schema)
    fresh = []
    for t in res["topics"]:
        t = t.strip().strip('"').rstrip(".")
        if t and not is_duplicate(t, existing + fresh):
            fresh.append(t)
    with topics_file.open("a", encoding="utf-8") as fh:
        fh.write(f"\n# --- ideas {dt.date.today()}{' ' + theme if theme else ''} ---\n" + "\n".join(fresh) + "\n")
    print(f"added {len(fresh)} topics to {topics_file.name}")
    return res.get("pattern", ""), fresh


@app.command()
def scout(query: str, channel: str = typer.Option(..., help="a name from channels.toml"),
          days: int = typer.Option(30, min=1, max=365, help="only videos published in the last N days")):
    """Find popular YouTube videos on a subject and let your AI say which ideas to remake. Nothing is downloaded, queued or posted."""
    load_env()
    from struffle import agents, db
    db.init()
    ids, problem = agents.scout(channel, query, days), None
    if not ids:
        print("no videos found, try other words or more --days")
        return
    try:
        agents.analyse(channel)
    except (Exception, SystemExit) as e:  # still show what was found
        problem = e
    for r in db.list_candidates(channel):
        if r["video_id"] in ids:
            print(f"\n{r['verdict'] or 'not judged':10}  {r['views_per_day']:>10,} views/day  {r['rights']:8}  {r['title']} ({r['owner']})\n            {r['url']}")
            if r["verdict"]:
                print(f"            {r['reason']}" + (f"\n            topic: {r['topic']}" if r["topic"] else ""))
    print("\nrights: claimed or standard = use the idea only. cc-by = the uploader's own label, check that they really own it.")
    if problem:
        print(f"FAILED to judge them: {problem}. Run the same command again.")
        raise typer.Exit(1)


@app.command()
def strategy(channel: str = typer.Option(..., help="a name from channels.toml"), n: int = typer.Option(15, min=1, max=60, help="how many new topics")):
    """See which of your videos did best on YouTube, and let your AI add topics that build on them to topics.txt."""
    load_env()
    from struffle import agents
    try:
        perf = agents.performance(channel)
        print(f"{channel}, {perf['start']} to {perf['end']}")
        for kind in ("shorts", "long"):
            for side, rows in perf[kind].items():
                if rows:
                    print(f"\n{side} {'Shorts' if kind == 'shorts' else 'long videos'}")
                for r in rows:
                    more = "watch numbers not ready" if r["averageViewPercentage"] is None else f"{r['averageViewPercentage']:.0f}% watched  +{r['subscribersGained']} subs  {r['shares']} shares"
                    print(f"  {r['views_per_day']:>9,} views/day  {r['views']:>9,} views  {more}  {r['title']}")
        pattern, topics = agents.strategy(perf, n)
    except (Exception, SystemExit) as e:
        print(f"FAILED: {e}")
        raise typer.Exit(1)
    print(f"\nwhat works: {pattern}\n\n" + "\n".join(topics))


if __name__ == "__main__":
    app()
