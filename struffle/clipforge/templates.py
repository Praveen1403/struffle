"""The three video templates and one run() entry point; the CLI and (later) the API both call it."""
from pathlib import Path

from clipforge.make import STYLES, no_progress


def _short(p: dict, job_dir, progress) -> Path:
    from clipforge.make import make_clip
    return make_clip(p["topic"], p.get("style") or "warm", p.get("voice"), job_dir=job_dir, progress=progress)


def _painting(p: dict, job_dir, progress) -> Path:
    from clipforge.painting import make_painting
    notes = p.get("notes")
    return make_painting(p["topic"], [Path(i) for i in p["images"]], p.get("minutes") or 8, p.get("voice") or "Amit",
                         Path(notes) if notes else None, job_dir=job_dir, progress=progress)


def _neural(p: dict, job_dir, progress) -> Path:
    from clipforge.neural import make_episode
    music = p.get("music")
    return make_episode(Path(p["episode"]), [Path(c) for c in p["clips"]], Path(music) if music else None, job_dir=job_dir, progress=progress)


TEMPLATES = {
    "short": {
        "aspect": "9:16", "composition": "ClipVideo", "length_s": (25, 47), "voice": "af_heart", "captions": "warm", "folder": "", "script_file": "script.json",
        "inputs": {
            "topic": {"type": "text", "required": True},
            "style": {"type": "choice", "options": list(STYLES), "default": "warm"},
            "voice": {"type": "text"},
        },
        "run": _short,
    },
    "painting-explainer": {
        "aspect": "16:9", "composition": "ClipVideo", "length_s": (30, 900), "voice": "Amit", "captions": "bottom, no animation", "folder": "hindi", "script_file": "work/script.json",
        "inputs": {
            "topic": {"type": "text", "required": True},
            "images": {"type": "images", "required": True, "help": "painting image files, main one first"},
            "minutes": {"type": "number", "min": 0.5, "max": 15, "default": 8},
            "voice": {"type": "text", "default": "Amit"},
            "notes": {"type": "file", "help": "text file of researched facts the script must stick to"},
        },
        "run": _painting,
    },
    "neural-episode": {
        "aspect": "9:16", "composition": "ShortVideo", "length_s": (28, 47), "voice": None, "captions": "pop", "folder": "neural", "script_file": None,
        "inputs": {
            "episode": {"type": "file", "required": True, "help": "storyboard file"},
            "clips": {"type": "clips", "required": True, "help": "your clips in order"},
            "music": {"type": "file", "help": "one track for the whole episode"},
        },
        "run": _neural,
    },
}


def check(template_name: str, params: dict) -> None:
    """Raise ValueError for an unknown template, a missing required input or a value of the wrong type or range."""
    if template_name not in TEMPLATES:
        raise ValueError(f"unknown template {template_name!r}, use one of {', '.join(TEMPLATES)}")
    for key, spec in TEMPLATES[template_name]["inputs"].items():
        v, kind = params.get(key), spec["type"]
        if v in (None, "", []):
            if spec.get("required"):
                raise ValueError(f"{template_name} needs: {key}")
            continue
        if kind in ("text", "choice") and not (isinstance(v, str) and len(v) <= 500):
            raise ValueError(f"{key} must be text of at most 500 characters")
        if kind == "choice" and v not in spec["options"]:
            raise ValueError(f"{key} must be one of {', '.join(spec['options'])}")
        if kind == "number" and (isinstance(v, bool) or not isinstance(v, (int, float)) or not spec["min"] <= v <= spec["max"]):
            raise ValueError(f"{key} must be a number from {spec['min']} to {spec['max']}")
        if kind == "file" and not isinstance(v, (str, Path)):
            raise ValueError(f"{key} must be a file path")
        if kind in ("images", "clips") and not (isinstance(v, list) and all(isinstance(i, (str, Path)) for i in v)):
            raise ValueError(f"{key} must be a list of file paths")


def run(template_name: str, params: dict, job_dir: Path | None = None, progress=no_progress) -> Path:
    """Run one template and return the finished mp4. job_dir=None means the template's usual folder under jobs/."""
    check(template_name, params)
    return TEMPLATES[template_name]["run"](params, Path(job_dir) if job_dir else None, progress)
