"""Episodes of a series: storyboard + your own finished clips -> library/episodes/<episode>/<name>.mp4."""
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
from difflib import SequenceMatcher
from pathlib import Path

from struffle.align import align
from struffle.make import JOBS, PUBLIC, REMOTION, _rw, no_progress, slugify

FONT = PUBLIC / "fonts" / "NotoSerif-Bold.ttf"
FIT = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,format=yuv420p"


def read_episode(path: Path) -> dict:
    """Title, lesson, opening text and title card from a storyboard file."""
    text = path.read_text()
    head = re.search(r"^# S(\d+) EP (\d+): (.+)$", text, re.M)
    lesson = re.search(r"^\*\*Lesson:\*\* (.+)$", text, re.M)
    topic = re.search(r"\*\*(?:AI t|T)opic:\*\* (.+)$", text, re.M)
    shots = re.split(r"^### Shot ", text, flags=re.M)[1:]
    if not (head and lesson and topic and shots):
        raise ValueError(f"{path} is not an episode storyboard (see the guide)")
    screen = [(m := re.search(r"\*\*On-screen text:\*\* (.+)$", s, re.M)) and m.group(1).strip() for s in shots]
    if not screen[-1]:
        raise ValueError(f"{path}: the last shot has no title card text")
    return {"season": int(head[1]), "episode": int(head[2]), "title": head[3].strip(), "lesson": lesson[1].strip(),
            "topic": topic[1].strip(), "hook": screen[0], "card": screen[-1],
            "words": " ".join(re.findall(r"^- \*\*[A-Z][A-Z .']*:\*\* (.+)$", "".join(shots), re.M)).split()}


def use_script_words(heard: list[dict], script: list[str]) -> list[dict] | None:
    """Script wording on whisper's timing. None when the speech is too far from the script to trust that."""
    norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    match = SequenceMatcher(None, [norm(w["text"]) for w in heard], [norm(w) for w in script], autojunk=False)
    if match.ratio() < 0.6:
        return None
    out = []
    for _, i1, i2, j1, j2 in match.get_opcodes():
        start = heard[i1]["startMs"] if i1 < i2 else heard[i1 - 1]["endMs"] if i1 else 0
        end = heard[i2 - 1]["endMs"] if i1 < i2 else max(start, heard[i1]["startMs"] if i1 < len(heard) else start)
        n = j2 - j1
        if n == i2 - i1:
            out += [{**h, "text": w} for h, w in zip(heard[i1:i2], script[j1:j2])]
        else:
            out += [{"text": w, "startMs": start + (end - start) * k // n, "endMs": start + (end - start) * (k + 1) // n} for k, w in enumerate(script[j1:j2])]
    return out


def captions_for(clips: list[Path], script: list[str], log) -> list[dict]:
    heard, offset = [], 0
    for clip in clips:  # one at a time: over a whole episode whisper's timing drifts across cuts
        end = offset + int(seconds(clip) * 1000)
        heard += [{"text": w["text"], "startMs": w["startMs"] + offset, "endMs": min(w["endMs"] + offset, end)} for w in align(clip) if w["startMs"] + offset < end]
        offset = end
    fixed = use_script_words(heard, script)
    if fixed is None:
        log("      WARNING: the clips don't say the script's lines, so captions show what was heard. Check them.")
    return heard if fixed is None else fixed


def post_text(ep: dict) -> str:
    """The series comes from .env. SERIES_TAGS is a comma list; its first three also become the hashtags."""
    name, handle = os.getenv("SERIES_NAME", ""), os.getenv("SERIES_HANDLE", "")
    tags = [t.strip() for t in os.getenv("SERIES_TAGS", "").split(",") if t.strip()]
    hashtags = " ".join("#" + t.replace(" ", "") for t in tags[:3])
    description = [ep["lesson"], f"Subscribe for more {handle}" if handle else "", hashtags]
    return (f"TITLE\n{ep['title']} | {name + ' ' if name else ''}S{ep['season']} E{ep['episode']}\n\n"
            "DESCRIPTION\n" + "\n\n".join(d for d in description if d) +
            f"\n\nTAGS\n{', '.join([*tags, ep['topic'].lower().replace(',', '')])}\n")


def build_props(video_url: str, captions: list[dict], hook: str | None, total_s: float) -> dict:
    return {
        "videoUrl": video_url, "durationInFrames": int(total_s * 30), "fps": 30, "width": 1080, "height": 1920, "effects": None,
        "hook": {"text": hook, "position": "top", "size": "M", "entranceAnimation": "spring", "displayDurationSec": 2.5} if hook else None,
        "subtitles": {
            "captions": captions, "position": "lower",
            "style": {"fontFamily": "Arial", "fontSize": 68, "fontColor": "#FFFFFF", "highlightColor": "#FFD600",
                      "borderColor": "#000000", "borderWidth": 4, "bgColor": "#000000", "bgOpacity": 0, "animation": "pop"},
        },
    }


def card_seconds(card: str) -> float:
    return min(5, max(2, len(card.split()) * 0.4))  # long enough to read


def seconds(media: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)], check=True, capture_output=True, text=True)
    return float(out.stdout)


def _ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


def join(clips: list[Path], card: str, music: Path | None, out: Path, tmp: Path) -> None:
    """Clips back to back, then the title card, then music under everything."""
    n, card_s = len(clips), card_seconds(card)
    (tmp / "card.txt").write_text(textwrap.fill(card, 20))
    inputs = [a for c in clips for a in ("-i", c)]
    parts = [f"[{i}:v]{FIT}[v{i}];[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]" for i in range(n)]
    parts.append(f"color=c=0x0B1640:s=1080x1920:r=30:d={card_s},drawtext=fontfile={FONT}:textfile={tmp / 'card.txt'}:expansion=none"
                 f":fontsize=84:fontcolor=white:line_spacing=20:text_align=C:x=(w-text_w)/2:y=(h-text_h)/2,format=yuv420p,setsar=1[v{n}]")
    parts.append(f"anullsrc=r=48000:cl=stereo:d={card_s}[a{n}]")
    parts.append("".join(f"[v{i}][a{i}]" for i in range(n + 1)) + f"concat=n={n + 1}:v=1:a=1[v][a]")
    _ffmpeg(*inputs, "-filter_complex", ";".join(parts), "-map", "[v]", "-map", "[a]", "-crf", 16, "-c:a", "pcm_s16le", tmp / "joined.mov")
    if music:
        total = seconds(tmp / "joined.mov")
        _ffmpeg("-i", tmp / "joined.mov", "-stream_loop", -1, "-i", music, "-filter_complex",
                f"[1:a]volume=0.12,afade=t=out:st={total - 1}:d=1[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", out)
    else:
        _ffmpeg("-i", tmp / "joined.mov", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", out)


def make_episode(episode: Path, clips: list[Path], music: Path | None, log=print, job_dir: Path | None = None, progress=no_progress) -> Path:
    ep = read_episode(episode)
    name = f"s{ep['season']}e{ep['episode']:02}-{slugify(ep['title'])}"
    job, pub = job_dir or JOBS / "episodes" / name, PUBLIC / "jobs" / f"episode-{name}"
    final = job / f"{name}.mp4"
    if final.exists():
        log(f"skip (done): {final}")
        progress("done", 100)
        return final
    job.mkdir(parents=True, exist_ok=True)
    pub.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            log(f"[1/3] join {len(clips)} clips")
            progress("join", 0)
            join(clips, ep["card"], music, pub / "joined.mp4", tmp)
            log("[2/3] captions")
            progress("captions", 33)
            captions = captions_for(clips, ep["words"], log)
            props = build_props(f"/public/jobs/{pub.name}/joined.mp4", captions, ep["hook"], seconds(pub / "joined.mp4"))
            _rw(tmp / "props.json", props)
            log(f"[3/3] render {props['durationInFrames'] / 30:.0f} s")
            progress("render", 66)
            subprocess.run(["npx", "remotion", "render", "src/index.ts", "ShortVideo", str(tmp / "render.mp4"), f"--props={tmp / 'props.json'}", "--log=error"],
                           cwd=REMOTION, check=True)
            shutil.move(tmp / "render.mp4", final)
    finally:
        shutil.rmtree(pub, ignore_errors=True)
    (job / "post.txt").write_text(post_text(ep))
    log(f"done: {final}")
    progress("done", 100)
    return final
