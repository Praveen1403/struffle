"""voice.wav -> word-level captions [{text, startMs, endMs}] via whisper-cli (same call as v5)."""
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WHISPER_MODEL = ROOT / "models" / "ggml-base.en.bin"


def to_captions(whisper_json: dict) -> list[dict]:
    """Map whisper-cli -oj -ml 1 -sow output to Remotion CaptionWord[]."""
    words = []
    for seg in whisper_json.get("transcription", []):
        text = seg.get("text", "").strip()
        if not text or text.startswith("["):  # skip [BLANK_AUDIO] style markers
            continue
        start, end = seg["offsets"]["from"], seg["offsets"]["to"]
        if words and not text[0].isalnum() and len(text) <= 2:
            words[-1]["text"] += text  # glue stray punctuation onto the previous word
            words[-1]["endMs"] = end
            continue
        words.append({"text": text, "startMs": start, "endMs": end})
    return words


def align(voice_wav: Path) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        wav16 = Path(tmp) / "v16.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice_wav), "-ar", "16000", "-ac", "1", str(wav16)], check=True)
        prefix = Path(tmp) / "w"
        subprocess.run(
            ["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(wav16), "-oj", "-ml", "1", "-sow", "-np", "-of", str(prefix)],
            check=True, capture_output=True,
        )
        return to_captions(json.loads(Path(f"{prefix}.json").read_text(encoding="utf-8")))
