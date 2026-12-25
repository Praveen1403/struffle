"""A real check of this computer: makes a short video, an episode and a thumbnail. Needs `struffle setup`, but no AI, key or account.
Run: uv run python tests/smoke.py"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from struffle import episode, make, painting
from struffle.align import align

HERE = make.ROOT / "library" / "_smoke"
shutil.rmtree(HERE, ignore_errors=True)
make.JOBS = episode.JOBS = HERE


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


# a Short: real voice, word timing and render; the script and the (empty) footage are given
job = HERE / "short"
job.mkdir(parents=True)
lines = [{"text": t, "visual": "sky", "ai_prompt": "sky"} for t in ("A paper boat floats on the river.", "It never needs a map.")]
make._rw(job / "script.json", {"title": "Paper boat", "kind": "tip", "hook": "Look closer", "caption": "c", "hashtags": ["#a"], "tags": ["boat"], "lines": lines})
make._rw(job / "media.json", [{"src": "", "kind": "none"}] * 2)
stages = []
short = make.make_clip("paper boat", job_dir=job, progress=lambda stage, pct: stages.append(stage))
assert "captions" in stages and 3 < episode.seconds(short) < 15, episode.seconds(short)
ffmpeg("-i", short, HERE / "voice.wav")
words = " ".join(w["text"] for w in align(HERE / "voice.wav"))
assert "boat" in words.lower(), words

# the voice engine must not report usage. It never does on test machines, so give it an environment that does not look like one
home = HERE / "home"
home.mkdir()
env = {k: v for k, v in os.environ.items() if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP")}
env |= dict.fromkeys(("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_CACHE_HOME"), str(home))
speak = "import sys; from pathlib import Path; from struffle.voice import make_voice; make_voice(['Hello.'], Path(sys.argv[1]))"
subprocess.run([sys.executable, "-c", speak, str(HERE / "quiet.wav")], check=True, env=env)
reports = [p for p in home.rglob("*") if ".onnxruntime" in p.parts and p.is_file()]
assert not reports, f"the voice engine saved usage reports: {reports}"

# an episode: joins two clips and adds a title card
for i, colour in enumerate(("red", "blue")):
    ffmpeg("-f", "lavfi", "-i", f"color={colour}:s=360x640:d=1:r=30", "-f", "lavfi", "-i", "sine=d=1", "-shortest", "-pix_fmt", "yuv420p", HERE / f"clip{i}.mp4")
board = Path(__file__).resolve().parent / "fixtures" / "ep01-the-paper-boat.md"
ep = episode.make_episode(board, [HERE / "clip0.mp4", HERE / "clip1.mp4"], None)
assert 3 < episode.seconds(ep) < 6
card = subprocess.run(["ffmpeg", "-loglevel", "error", "-sseof", "-1", "-i", str(ep), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], check=True, capture_output=True).stdout
assert max(card) > 200, "the title card has no words"  # white words on dark blue

# a thumbnail with Hindi words
pub = make.PUBLIC / "jobs" / "smoke"
pub.mkdir(parents=True, exist_ok=True)
ffmpeg("-f", "lavfi", "-i", "testsrc=s=800x600", "-frames:v", "1", pub / "p.jpg")
painting.backdrop(pub / "p.jpg")
painting.make_thumbnail("smoke", "p.jpg", {"text": "नाव", "x": 0.5, "y": 0.5, "zoom": 1}, HERE / "thumbnail.jpg")
shutil.rmtree(pub)
assert (HERE / "thumbnail.jpg").stat().st_size > 10_000
print("\nThis computer can make videos.")
shutil.rmtree(HERE)
