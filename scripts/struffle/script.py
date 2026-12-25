"""Topic -> script dict, written by the AI chosen in Settings."""
import json
import os
import re

from struffle.llm import ask

# Word ranges per kind (measured: Kokoro speed 1.1 speaks ~190 wpm -> tip 25-35 s, story up to ~45 s).
WORDS = {"tip": (80, 110), "story": (111, 140)}
WPM = 190

SYSTEM = """You write YouTube Shorts scripts for {channel}.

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


# A longer landscape video keeps the channel's voice and rules; only these lines of the prompt change.
LONG = {
    "BODY": "one clear question or idea, opened up step by step in 3 to 5 parts that follow from each other, with concrete examples. Only facts you are sure of: leave out exact numbers, dates and quotes you are not certain about.",
    "LAST LINE": "one warm closing thought that answers the hook, or one small thing to try.",
    "VISUALS": "each line gets a 2-4 word Pexels stock-video search for real footage that shows what the line talks about, different from its neighbours, and a short photographic AI image prompt (natural light, wide).",
    "KIND": 'always "story".',
}


def system_prompt(minutes: float | None = None) -> str:
    """The prompt for your channel: its name and what it is about come from Settings. minutes = a landscape video of that length."""
    name, about = os.getenv("CHANNEL_NAME", ""), os.getenv("CHANNEL_ABOUT", "").rstrip(".") or "a friendly channel with short, useful videos"
    channel = f'"{name}", {about}' if name else about
    if not minutes:
        return SYSTEM.replace("{channel}", channel)
    words = round(minutes * WPM)
    new = {**LONG, "LENGTH": f"about {words} spoken words in total, in about {max(8, words // 19)} lines of 15-25 words. Count carefully."}
    lines = [f"{k}: {new[k]}" if (k := l.split(":")[0]) in new else l for l in SYSTEM.replace("YouTube Shorts", "YouTube video", 1).splitlines()]
    return "\n".join(lines).replace("{channel}", channel)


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


def validate(script: dict, minutes: float | None = None) -> str | None:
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
    if minutes:
        want = minutes * WPM
        if not want * 0.75 <= n <= want * 1.25:
            return f"{n} spoken words, needs about {want:.0f}, so {'add lines' if n < want else 'cut lines'}"
    elif not lo <= n <= hi:
        fix = f"write {lo + 12 - n} more words: add lines and make each line 12 to 15 words" if n < lo else f"cut {n - hi + 5} words"
        return f"{n} words, needs {WORDS['tip'][0]}-{WORDS['tip'][1]} (tip) or up to {hi} (story), so {fix}"
    # the model's label is unreliable; length decides, and drives the audio-length limit later
    script["kind"] = "tip" if n <= WORDS["tip"][1] and not minutes else "story"
    if len(script["hook"].split()) > HOOK_MAX:  # checked last so write_script can trim it as a final fallback
        return f"hook is {len(script['hook'].split())} words, must be 3-{HOOK_MAX} words and differ from line 1"
    return None


def write_script(topic: str, feedback: str | None = None, attempts: int = 4, minutes: float | None = None) -> dict:
    """Generate a script; retry with the validation problem as feedback."""
    messages = [{"role": "user", "content": f"Topic: {topic}"}]
    if feedback:
        messages.append({"role": "user", "content": feedback})
    problem = "no attempt"
    for attempt in range(attempts):
        script = ask(messages, system_prompt(minutes), SCHEMA)
        problem = validate(script, minutes)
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
