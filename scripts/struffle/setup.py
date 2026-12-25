"""`struffle setup`: check the tools, download the models, build the UI. Safe to rerun; never overwrites your files."""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import httpx

from struffle import llm, publish
from struffle.align import WHISPER_MODEL
from struffle.make import ROOT, no_progress, run_node

MODELS = ROOT / "models"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
# name -> (address, bytes, sha256)
DOWNLOADS = {
    "kokoro-v1.0.onnx": (KOKORO + "kokoro-v1.0.onnx", 325532387, None),
    "voices-v1.0.bin": (KOKORO + "voices-v1.0.bin", 28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    WHISPER_MODEL.name: ("https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin", 147964211,
                         "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002"),
}


def _ai() -> tuple[bool, str]:
    try:
        name = llm.current()
    except llm.AIError as e:
        return False, str(e)
    label = llm.PROVIDERS[name]["label"]
    if name == "claude-cli":
        return bool(shutil.which("claude")), "install the Claude command line, or pick another AI in Settings"
    if not llm.model(name):
        return False, f"pick a model for {label} in Settings"
    if name in ("openai", "gemini", "openrouter") and not llm.has_key(name):
        return False, f"add your {label} key in Settings"
    return bool(llm.address(name)) or name == "anthropic", f"set the {label} address in Settings"


def checks() -> list[dict]:
    """What is ready, as {id, label, ok, needed, fix}. Never a secret value."""
    ai_ok, ai_fix = _ai()
    rows = [
        ("ffmpeg", "ffmpeg", bool(shutil.which("ffmpeg") and shutil.which("ffprobe")), True, "Mac: brew install ffmpeg. Windows: scoop install ffmpeg. Linux: use your package manager"),
        ("node", "Node.js", bool(shutil.which("npx")), True, "install Node.js 20 or newer from nodejs.org"),
        ("whisper", "whisper-cli (captions)", bool(shutil.which("whisper-cli")), True, "Mac: brew install whisper-cpp (Intel: see the README). Windows: scoop install whisper-cpp. Linux: build whisper.cpp from github.com/ggml-org/whisper.cpp"),
        ("models", "Voice and caption models", all((MODELS / n).exists() for n in DOWNLOADS), True, "run: uv run struffle setup"),
        ("remotion", "Video renderer", (ROOT / "remotion" / "node_modules").is_dir(), True, "run: uv run struffle setup"),
        ("ai", "AI for scripts", ai_ok, True, ai_fix),
        ("pexels", "Pexels key (real footage)", bool(os.getenv("PEXELS_API_KEY")), False, "free at pexels.com/api; without it scenes use AI images"),
        ("google", "Google client file (YouTube uploads)", publish.SECRET.exists(), False, "see 'Upload to YouTube' in the README"),
    ]
    return [dict(zip(("id", "label", "ok", "needed", "fix"), r)) for r in rows]


def download(name: str, progress=no_progress) -> None:
    """Fetch one model to a temporary file, check it, then give it its real name."""
    url, size, sha = DOWNLOADS[name]
    MODELS.mkdir(exist_ok=True)
    tmp, digest, got = MODELS / f"{name}.part", hashlib.sha256(), 0
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r, tmp.open("wb") as fh:
            r.raise_for_status()
            for chunk in r.iter_bytes(1 << 20):
                fh.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                progress(name, min(100, got * 100 // size))
        if got != size or (sha and digest.hexdigest() != sha):
            raise RuntimeError(f"{name} did not download correctly. Run setup again.")
        tmp.rename(MODELS / name)
    finally:
        tmp.unlink(missing_ok=True)


def _packages_old(folder: Path) -> bool:
    """No packages yet, or an update (git pull) changed the list since npm installed them."""
    installed = folder / "node_modules" / ".package-lock.json"  # npm writes this on every install
    return not installed.exists() or (folder / "package-lock.json").stat().st_mtime > installed.stat().st_mtime


def _copy_example(example: Path, real: Path, log) -> None:
    if not real.exists():
        shutil.copyfile(example, real)
        real.chmod(0o600)
        log(f"created {real.name}")


def run(log=print) -> bool:
    """Do every step that is still missing. True when everything needed is ready."""
    _copy_example(ROOT / ".env.example", ROOT / ".env", log)
    _copy_example(ROOT / "channels.example.toml", ROOT / "channels.toml", log)
    for name, (_, size, _) in DOWNLOADS.items():
        if not (MODELS / name).exists():
            log(f"downloading {name} ({size // 1_000_000} MB)")
            shown = [0]

            def progress(_, pct):
                if pct >= shown[0] + 25:
                    shown[0] = pct
                    log(f"  {pct}%")
            download(name, progress)
    if shutil.which("npm"):
        for part in ("remotion", "ui"):  # ui/ also reads the video code in remotion/, so remotion goes first
            if _packages_old(ROOT / part):
                log(f"installing {part} packages")
                run_node("npm", "ci", "--no-audit", "--no-fund", cwd=ROOT / part)
        log("building the UI")
        run_node("npm", "run", "build", cwd=ROOT / "ui", stdout=subprocess.DEVNULL)
    ready = True
    for c in checks():
        ready &= c["ok"] or not c["needed"]
        log(f"{'ok     ' if c['ok'] else 'MISSING' if c['needed'] else 'later  '} {c['label']}" + ("" if c["ok"] else f": {c['fix']}"))
    log("\nReady. Start with: uv run struffle serve" if ready else "\nFix what is MISSING. The AI can also be set in Settings after: uv run struffle serve")
    return ready
