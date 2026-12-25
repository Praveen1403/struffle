"""Script lines -> one loudness-normalised voice.wav plus exact per-line time spans."""
import hashlib
import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

os.environ["ORT_DISABLE_TELEMETRY"] = "1"  # the voice engine reports usage to Microsoft unless this is set before it loads
from kokoro_onnx import Kokoro  # noqa: E402

MODELS = Path(__file__).resolve().parents[2] / "models"
VOICE_LAB = Path(__file__).resolve().parents[3] / "voice-lab"  # own venv: the Indic-Speak model needs mlx and torch
INDIC_VOICES = ("Amit", "Kavya")
GAP_S = 0.18  # breath between lines; Kokoro trims edge silence


@lru_cache(maxsize=1)
def _kokoro() -> Kokoro:
    return Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))


def _indic(lines: list[str], voice: str, keep: Path) -> list[tuple[np.ndarray, int]]:
    """Voice lines with Indic-Speak. Takes stay in `keep`, so a rerun only voices new or changed lines."""
    keep.mkdir(parents=True, exist_ok=True)
    wavs = [keep / f"{hashlib.sha1(f'{voice}|{t}'.encode()).hexdigest()[:12]}.wav" for t in lines]
    todo = [{"text": t, "wav": str(w.resolve())} for t, w in zip(lines, wavs) if not w.exists()]
    if todo:
        jobs = keep / "todo.json"
        jobs.write_text(json.dumps(todo, ensure_ascii=False), encoding="utf-8")
        subprocess.run([str(VOICE_LAB / ".venv/bin/python"), str(VOICE_LAB / "speak.py"), voice, str(jobs.resolve())], check=True)
        jobs.unlink()
    return [sf.read(w, dtype="float32") for w in wavs]


def make_voice(lines: list[str], out_wav: Path, voice: str = "af_heart", speed: float = 1.1) -> list[tuple[int, int]]:
    """Write out_wav and return [(start_ms, end_ms)] per line."""
    lang = "hi" if voice.startswith("h") else "en-us"  # Kokoro names Hindi voices hf_* and hm_*
    return _join((_kokoro().create(text, voice=voice, speed=speed, lang=lang) for text in lines), out_wav)


def make_indic_voice(lines: list[str], out_wav: Path, voice: str, keep: Path) -> list[tuple[int, int]]:
    return _join(_indic(lines, voice, keep), out_wav)


def _join(takes, out_wav: Path) -> list[tuple[int, int]]:
    """Join (samples, rate) takes into out_wav and return each one's time span."""
    chunks, spans, t = [], [], 0
    sr = 24000
    for samples, sr in takes:
        start = t
        t += len(samples)
        spans.append((start * 1000 // sr, t * 1000 // sr))
        gap = np.zeros(int(GAP_S * sr), dtype=np.float32)
        chunks += [samples, gap]
        t += len(gap)
    raw = out_wav.with_name("voice_raw.wav")
    sf.write(raw, np.concatenate(chunks), sr)
    # loudnorm to the -14 LUFS Shorts target; 48 kHz for the render
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", str(out_wav)],
        check=True,
    )
    raw.unlink()
    return spans


def duration_s(wav: Path) -> float:
    return sf.info(str(wav)).duration
