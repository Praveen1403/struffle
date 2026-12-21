"""Topic -> script dict, written by Claude through the claude CLI (uses your Claude quota)."""
import json
import os
import re
import subprocess
import time

# Word ranges per kind (measured: Kokoro speed 1.1 speaks ~190 wpm -> tip 25-35 s, story up to ~45 s).
WORDS = {"tip": (80, 110), "story": (111, 140)}

SYSTEM = """You write YouTube Shorts scripts for "My Channel", a calm channel about small habits, wellness, nature and what makes us human.

VOICE: warm, hopeful, plain words, like a kind friend talking. Short sentences. Second person ("you").
HOOK (first line, said in 2 seconds): spark curiosity or wonder. Good shapes: a surprising simple fact; "Stop X. Try Y."; "This tiny habit..."; a question the viewer has felt. Never fear, shame, outrage or "you're doing it wrong".
BODY: one idea only. Why it helps (simply, no exact medical numbers), then how to do it in a concrete scene.
LAST LINE: one gentle, doable action that fits the topic's time of day (a morning habit -> "Tomorrow morning, try..."; an evening habit -> "Tonight, try..."), worded so it flows back into the hook when the video loops.
NEVER: dark psychology, manipulation, miracle cures, diagnoses, supplements, medical claims, invented studies or statistics, "in today's fast-paced world", "unlock", "journey", "game-changer", "delve", em dashes, hashtags in the lines.
VISUALS: each line gets a 2-4 word Pexels stock-video search (real footage: nature, light, hands, people, calm homes) and a short photographic AI image prompt (warm natural light, soft colors, vertical).
KIND: "story" for humanity/history/wonder topics, "tip" for habits and routines.
LENGTH: tip = 80-110 spoken words in 7-10 lines. story = 111-140 words in 9-12 lines. Count carefully.
HOOK FIELD: a 3-7 word on-screen headline (most viewers scroll muted), different from line 1. Never more than 7 words.
TITLE: a YouTube title under 60 characters, clear and searchable, no hashtags, no emoji.
CAPTION: the YouTube description, 2-3 warm sentences that use the topic's main search words naturally. No hashtags in it.
HASHTAGS: exactly 3, the most relevant to this exact topic, most specific first. No generic ones like #shorts, #viral or #fyp.
TAGS: 10-15 YouTube search tags for this video, lowercase, no "#", mostly 2-4 word phrases people really type, most relevant first.
Output JSON only."""

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "kind": {"type": "string", "enum": ["tip", "story"]},
        "hook": {"type": "string"},
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "visual": {"type": "string"},
                    "ai_prompt": {"type": "string"},
                },
                "required": ["text", "visual", "ai_prompt"],
            },
        },
        "caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
        "tags": {"type": "array", "items": {"type": "string"}, "minItems": 10, "maxItems": 15},
    },
    "required": ["title", "kind", "hook", "lines", "caption", "hashtags", "tags"],
}


def word_count(script: dict) -> int:
    return sum(len(l["text"].split()) for l in script["lines"])


HOOK_MAX = 7  # on-screen for 2.5 s, must read at a glance


def clean_hashtags(raw: list[str]) -> list[str]:
    """At most 3 distinct hashtags, letters and digits only."""
    words = [re.sub(r"\W", "", h) for h in raw]
    return ["#" + w for w in dict.fromkeys(w.lower() for w in words if w)][:3]


def clean_tags(raw: list[str], limit: int = 450) -> list[str]:
    """Distinct tags that fit YouTube's 500-character tag box."""
    out, used = [], 0
    for t in dict.fromkeys(re.sub(r"[#,<>\"]", "", t).strip().lower() for t in raw):
        if t and used + len(t) + 2 <= limit:
            out.append(t)
            used += len(t) + 2
    return out


def validate(script: dict) -> str | None:
    """Return a problem description, or None if the script is usable."""
    for key in SCHEMA["required"]:
        if not script.get(key):
            return f"missing {key}"
    if any(not l.get("text", "").strip() or not l.get("visual", "").strip() for l in script["lines"]):
        return "empty line text or visual"
    for l in script["lines"]:  # model ignores the no-em-dash rule sometimes
        l["text"] = re.sub(r"\s*[—–]\s*", ", ", l["text"])
    if len(clean_hashtags(script["hashtags"])) < 3:
        return "needs exactly 3 different hashtags"
    if len(script["title"]) > 100:
        return "title is over 100 characters"
    n = word_count(script)
    lo, hi = WORDS["tip"][0], WORDS["story"][1]
    if not lo <= n <= hi:
        return f"{n} words, needs {WORDS['tip'][0]}-{WORDS['tip'][1]} (tip) or up to {hi} (story)"
    # the model's label is unreliable; length decides, and drives the audio-length limit later
    script["kind"] = "tip" if n <= WORDS["tip"][1] else "story"
    if len(script["hook"].split()) > HOOK_MAX:  # checked last so write_script can trim it as a final fallback
        return f"hook is {len(script['hook'].split())} words, must be 3-{HOOK_MAX} words and differ from line 1"
    return None


LIMIT_TRIES = 36  # x 10 min: outlasts a 5-hour window


def is_limited(res: dict) -> bool:
    return bool(res.get("is_error")) and (res.get("api_error_status") == 429 or "limit" in str(res.get("result")).lower())


def _claude(messages: list[dict], system: str = SYSTEM, schema: dict = SCHEMA,
            tools: str = "", cwd=None) -> dict:
    system += "\n\nJSON schema:\n" + json.dumps(schema)
    prompt = "\n\n".join(
        f"[{m['role']}]\n{m['content']}" for m in messages if m["role"] != "system"
    )
    model = ["--model", os.environ["CLAUDE_MODEL"]] if os.getenv("CLAUDE_MODEL") else []  # else your CLI default
    # lean flags: without them every call also sends ~38k tokens of plugins, tools and skills
    cmd = ["claude", "-p", prompt, "--system-prompt", system, "--safe-mode", "--tools", tools,
           "--no-session-persistence", "--output-format", "json", *model]
    for _ in range(LIMIT_TRIES):
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=cwd)
        try:
            res = json.loads(out.stdout)
        except json.JSONDecodeError:
            res = {}
        if not is_limited(res):
            break
        print(f"claude usage limit, retrying in 10 min: {res.get('result')}", flush=True)
        time.sleep(600)
    else:
        raise SystemExit("claude usage limit did not clear in 6 h; rerun ./run_all.sh later to continue")
    if out.returncode or res.get("is_error") or not res.get("result"):
        raise RuntimeError(f"claude -p failed: {(out.stdout or out.stderr)[:300]}")
    text = res["result"]
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError(f"claude returned no JSON: {text[:200]}")
    return json.loads(m.group(0))


def write_script(topic: str, feedback: str | None = None, attempts: int = 2) -> dict:
    """Generate a script; retry with the validation problem as feedback."""
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"Topic: {topic}"}]
    if feedback:
        messages.append({"role": "user", "content": feedback})
    problem = "no attempt"
    for attempt in range(attempts):
        script = _claude(messages)
        problem = validate(script)
        if problem and problem.startswith("hook") and attempt == attempts - 1:
            script["hook"], problem = " ".join(script["hook"].split()[:HOOK_MAX]), None  # don't lose a good script over the hook
        if problem is None:
            script["hashtags"] = clean_hashtags(script["hashtags"])
            script["tags"] = clean_tags(script["tags"])
            return script
        messages += [
            {"role": "assistant", "content": json.dumps(script)},
            {"role": "user", "content": f"Fix this: {problem}. Return the full JSON again."},
        ]
    raise RuntimeError(f"script for {topic!r} still invalid: {problem}")
