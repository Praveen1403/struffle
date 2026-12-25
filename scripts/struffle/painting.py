"""Topic + painting images -> Hindi 16:9 explainer. Claude looks at the images and picks a close-up for every line."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from struffle.make import BGM_SRC, JOBS, PUBLIC, REMOTION, _rw, no_progress, run_node, scene_spans, slugify
from struffle.llm import ask
from struffle.script import clean_hashtags, clean_tags, word_count
from struffle.voice import INDIC_VOICES, duration_s, make_indic_voice, make_voice

WPM = 145  # measured over a 2-minute video: Amit, pauses included (Kokoro Hindi and Kavya are within 5%)

SYSTEM = """You write narration for a Hindi YouTube channel that tells the story hidden inside a painting.
First look closely at every image you are given.

LANGUAGE: simple spoken Hindi in Devanagari, the way a good storyteller talks. Everyday English words are fine, written in Devanagari. Write numbers and years as Hindi words. No Latin letters in "text".
STORY: open with the mystery in the first two lines. Then go clue by clue through what is visible in the painting, build to the answer, and end with one clear moral a viewer can use in daily life. No "नमस्कार दोस्तों", no "subscribe", no lecture about art movements.
FACTS: never invent dates, quotes, prices or events. If FACT NOTES are given, use only those facts plus what is visible. Say "कहा जाता है" for legends. Put every factual claim that a person should verify in facts_to_check, in English.
LINES: each line is 1-2 spoken sentences, 12-28 words.
FOCUS: every line says where the camera looks while it is spoken: image (0 = first file), x and y (0-1 from the left and top, the centre of the detail), zoom (1 = whole painting, 2-5 = close-up). It must show what the line talks about. Use the whole painting (0.5, 0.5, 1) for the opening and now and then after. Do not repeat the same focus on neighbouring lines.
TITLE: Hindi, under 70 characters, a curiosity question, true to the video. CAPTION: 2-3 Hindi sentences. HASHTAGS: exactly 3, Latin letters. TAGS: 10-15 search phrases, mixed Hindi and Latin letters.
CHAPTERS: 5-8, each the line number it starts on (first = 0, at least 2 lines apart) and a 2-5 word Hindi name.
THUMBNAIL: 2-5 big Hindi words that ask the mystery, split into 2-3 short rows with "\n", plus the image and focus to show beside them (faces or the clue, zoom 1.5-3).
PINNED_COMMENT: one Hindi question that makes viewers reply. CREDITS: one English line per image used: artist or press, title, year if known, source, licence, from the notes only.
When done, output JSON only."""

_num = {"type": "number"}
_strs = {"type": "array", "items": {"type": "string"}}
_focus = {"image": {"type": "integer"}, "x": _num, "y": _num, "zoom": _num}
SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "lines": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"}, **_focus},
            "required": ["text", "image", "x", "y", "zoom"]}},
        "caption": {"type": "string"}, "hashtags": _strs, "tags": _strs, "facts_to_check": _strs,
        "chapters": {"type": "array", "items": {"type": "object", "properties": {"line": {"type": "integer"}, "name": {"type": "string"}}, "required": ["line", "name"]}},
        "thumbnail": {"type": "object", "properties": {"text": {"type": "string"}, **_focus}, "required": ["text", "image", "x", "y", "zoom"]},
        "pinned_comment": {"type": "string"}, "credits": _strs,
    },
    "required": ["title", "lines", "caption", "hashtags", "tags", "facts_to_check", "chapters", "thumbnail", "pinned_comment", "credits"],
}


def job_slug(topic: str, image: Path) -> str:
    """paintings/<story>/x.jpg -> <story>. Elsewhere, Hindi topics have no a-z letters, so use the image name plus a topic hash."""
    if image.resolve().parent.parent.name == "paintings":
        return image.resolve().parent.name
    if topic.isascii() and slugify(topic):
        return slugify(topic)
    return f"{slugify(image.stem) or 'painting'}-{hashlib.sha1(topic.encode()).hexdigest()[:6]}"


def validate(script: dict, n_images: int, minutes: float) -> str | None:
    for key in SCHEMA["required"]:
        if key not in script or (key != "facts_to_check" and not script[key]):
            return f"missing {key}"
    for i, l in [*enumerate(script["lines"]), ("thumbnail", script["thumbnail"])]:
        if not str(l.get("text", "")).strip():
            return f"line {i} has no text"
        if l.get("image") not in range(n_images):
            return f"line {i}: image must be 0-{n_images - 1}"
        if not all(isinstance(l.get(k), (int, float)) for k in ("x", "y", "zoom")):
            return f"line {i}: x, y and zoom must be numbers"
        if not (0 <= l["x"] <= 1 and 0 <= l["y"] <= 1 and 1 <= l["zoom"] <= 6):
            return f"line {i}: x and y must be 0-1 and zoom 1-6"
    starts = [c["line"] for c in script["chapters"]]
    if starts[0] != 0 or starts != sorted(set(starts)) or starts[-1] >= len(script["lines"]):
        return f"chapters must start at line 0 and rise, all below {len(script['lines'])}"
    n, want = word_count(script), minutes * WPM
    if not want * 0.75 <= n <= want * 1.25:
        return f"{n} spoken words, needs about {want:.0f}"
    return None


def write_script(topic: str, images: list[str], minutes: float, notes: str, cwd: Path) -> dict:
    request = f"Topic: {topic}\nImage files: {', '.join(images)}\nLength: about {minutes * WPM:.0f} spoken words in total."
    if notes:
        request += f"\n\nFACT NOTES:\n{notes}"
    messages = [{"role": "user", "content": request}]
    for _ in range(3):
        script = ask(messages, SYSTEM, SCHEMA, images=[cwd / i for i in images])
        problem = validate(script, len(images), minutes)
        if problem is None:
            script["hashtags"], script["tags"] = clean_hashtags(script["hashtags"]), clean_tags(script["tags"])
            return script
        messages = [messages[0], {"role": "user", "content": f"Your last draft had this problem: {problem}. Write it again and fix that."}]
    raise RuntimeError(f"script for {topic!r} still invalid: {problem}")


def line_captions(lines: list[str], spans) -> list[dict]:
    """Word timings from the known line timings."""
    # shortcut: splits each line's time by word length, so words can be off by a fraction of a second; use multilingual whisper if it shows
    out = []
    for text, (start, end) in zip(lines, spans):
        words = text.split()
        total, used = sum(len(w) + 1 for w in words), 0
        for w in words:
            a = start + (end - start) * used // total
            used += len(w) + 1
            out.append({"text": w, "startMs": a, "endMs": start + (end - start) * used // total})
    return out


def aspect(image: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(image)],
                         check=True, capture_output=True, text=True).stdout
    w, h = out.strip().strip(",").split(",")[:2]
    return int(w) / int(h)


def backdrop(image: Path) -> str:
    """Blurred 16:9 copy; blurring once here is far cheaper than in every rendered frame."""
    out = image.with_name(f"{image.stem}_backdrop.jpg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(image), "-frames:v", "1", "-vf",
                    "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,gblur=sigma=40", str(out)], check=True)
    return out.name


def build_props(slug: str, script: dict, images: list[str], aspects: list[float], spans, total_ms: int) -> dict:
    return {
        "fps": 30, "width": 1920, "height": 1080, "durationInFrames": int(total_ms / 1000 * 30) + 1,
        "voiceSrc": f"jobs/{slug}/voice.wav",
        "musicSrc": "bgm.wav" if (PUBLIC / "bgm.wav").exists() else None, "musicVolume": 0.08,
        "handle": os.getenv("PAINT_HANDLE", ""), "accent": "#FFD66B", "hook": None,
        "subtitles": {
            "captions": line_captions([l["text"] for l in script["lines"]], spans), "position": "bottom",
            "style": {"fontFamily": "Montserrat", "fontSize": 58, "fontColor": "#FFFFFF", "highlightColor": "#FFD66B",
                      "borderColor": "#000000", "borderWidth": 3, "bgColor": "#000000", "bgOpacity": 0, "animation": "none"},
        },
        "scenes": [
            {"src": f"jobs/{slug}/{images[l['image']]}", "kind": "image", "startMs": a, "endMs": b,
             "focus": {"x": l["x"], "y": l["y"], "zoom": l["zoom"], "aspect": aspects[l["image"]],
                       "backdrop": f"jobs/{slug}/{Path(images[l['image']]).stem}_backdrop.jpg"}}
            for l, (a, b) in zip(script["lines"], scene_spans(spans, total_ms))
        ],
    }


def _stamp(ms: int) -> str:
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def srt(lines: list[str], spans) -> str:
    """Subtitle file for YouTube: a new cue at every sentence end, new line, or 10 words."""
    cues = []
    for text, span in zip(lines, spans):
        cue = []
        words = line_captions([text], [span])
        for k, w in enumerate(words, 1):
            cue.append(w)
            if w["text"][-1] in "।?!" or len(cue) >= 10 or k == len(words):
                cues.append(cue)
                cue = []
    return "\n".join(f"{n}\n{_stamp(c[0]['startMs'])} --> {_stamp(c[-1]['endMs'])}\n{' '.join(w['text'] for w in c)}\n" for n, c in enumerate(cues, 1))


def upload_text(script: dict, spans, voice: str = "") -> str:
    """Everything YouTube asks for at upload, in the order its form asks."""
    chapters = "\n".join(f"{spans[c['line']][0] // 60000:02}:{spans[c['line']][0] // 1000 % 60:02} {c['name']}" for c in script["chapters"])
    credit = "\nVoice: built with Indic-Speak from Bodhan AI / AI4Bharat" if voice in INDIC_VOICES else ""
    return f"""=== TITLE ===
{script['title']}

=== DESCRIPTION ===
{script['caption']}

{chapters}

Images:
{chr(10).join(script['credits'])}
{credit}

{' '.join(script['hashtags'])}

=== TAGS (paste in one go) ===
{', '.join(script['tags'])}

=== EVERY OTHER FIELD ===
Thumbnail: thumbnail.jpg
Subtitles: upload captions.srt, choose "With timing"
Playlist: पेंटिंग के रहस्य
Audience: No, it's not made for kids
Video, title and description language: Hindi
Category: Education
License: Standard YouTube License
Comments: On, hold potentially inappropriate ones for review
End screen: last 10 seconds, Subscribe button + "Best for viewer" video
Visibility: Private first. When Checks finish and you have watched it once, switch to Public

=== PINNED COMMENT ===
{script['pinned_comment']}

=== CHECK THESE FACTS BEFORE UPLOADING (do not paste) ===
{chr(10).join('- ' + f for f in script['facts_to_check']) or '- none listed'}
"""


def make_thumbnail(slug: str, image: str, t: dict, out: Path) -> None:
    """Big Hindi words beside a close-up of the painting. `image` must already be in the job's public folder."""
    props = {"src": f"jobs/{slug}/{image}", "backdrop": f"jobs/{slug}/{Path(image).stem}_backdrop.jpg",
             "aspect": aspect(PUBLIC / "jobs" / slug / image), **{k: t[k] for k in ("text", "x", "y", "zoom")}}
    with tempfile.TemporaryDirectory() as tmp:  # a file: Windows breaks JSON on the command line
        _rw(Path(tmp) / "props.json", props)
        run_node("npx", "remotion", "still", "src/index.ts", "Thumbnail", out, f"--props={Path(tmp) / 'props.json'}",
                 "--scale=2", "--image-format=jpeg", "--jpeg-quality=85", "--log=error", cwd=REMOTION)


def make_painting(topic: str, images: list[Path], minutes: float, voice: str, notes: Path | None, log=print,
                  job_dir: Path | None = None, progress=no_progress) -> Path:
    slug = job_slug(topic, images[0])
    job, pub = job_dir or JOBS / "hindi" / slug, PUBLIC / "jobs" / slug
    work = job / "work"  # the job folder itself holds only the four files you upload
    final = job / f"{slug}.mp4"
    if final.exists():
        log(f"skip (done): {final}")
        progress("done", 100)
        return final
    work.mkdir(parents=True, exist_ok=True)
    pub.mkdir(parents=True, exist_ok=True)
    if not (PUBLIC / "bgm.wav").exists() and BGM_SRC.exists():
        shutil.copy(BGM_SRC, PUBLIC / "bgm.wav")
    names = [f"painting_{i}{p.suffix.lower()}" for i, p in enumerate(images)]
    for p, name in zip(images, names):
        shutil.copy(p, pub / name)
        backdrop(pub / name)

    script_f, spans_f, wav = work / "script.json", work / "spans.json", pub / "voice.wav"
    if not script_f.exists():
        log(f"[1/3] script: {topic}")
        progress("script", 0)
        _rw(script_f, write_script(topic, names, minutes, notes.read_text(encoding="utf-8") if notes else "", pub))
    script = _rw(script_f)
    if not (spans_f.exists() and wav.exists()):
        log("[2/3] voice")
        progress("voice", 33)
        texts = [l["text"] for l in script["lines"]]
        _rw(spans_f, make_indic_voice(texts, wav, voice, work / "voice_lines") if voice in INDIC_VOICES else make_voice(texts, wav, voice, speed=1.0))
    spans = _rw(spans_f)
    total_ms = int(duration_s(wav) * 1000) + 300

    (job / "captions.srt").write_text(srt([l["text"] for l in script["lines"]], spans), encoding="utf-8")
    if "chapters" in script:  # Shakuntala's script is older; its upload.txt and thumbnail were made by hand
        (job / "upload.txt").write_text(upload_text(script, spans, voice), encoding="utf-8")
        make_thumbnail(slug, names[script["thumbnail"]["image"]], script["thumbnail"], job / "thumbnail.jpg")

    props_f = work / "props.json"
    _rw(props_f, build_props(slug, script, names, [aspect(pub / n) for n in names], spans, total_ms))
    log(f"[3/3] render {total_ms / 1000:.0f} s")
    progress("render", 66)
    tmp = work / "render.mp4"
    run_node("npx", "remotion", "render", "src/index.ts", "ClipVideo", tmp, f"--props={props_f}", "--log=error", cwd=REMOTION)
    tmp.rename(final)
    # script.json stays, so a wording fix only needs the video deleted and a rerun
    props_f.unlink()
    spans_f.unlink()
    shutil.rmtree(pub, ignore_errors=True)
    log(f"done: {final}")
    progress("done", 100)
    return final
