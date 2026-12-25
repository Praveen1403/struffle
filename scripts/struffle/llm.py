"""One ask() for every AI provider: messages plus a JSON schema in, a dict out. The choice and the keys live in .env."""
import base64
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

# key: whether it takes an API key. style: which function below talks to it.
PROVIDERS = {
    "claude-cli": {"label": "Claude command line", "style": "cli", "key": False},
    "anthropic": {"label": "Anthropic", "style": "anthropic", "key": True, "model": "claude-opus-5-6"},
    "openai": {"label": "OpenAI", "style": "openai", "key": True, "url": "https://api.openai.com/v1"},
    "gemini": {"label": "Google Gemini", "style": "openai", "key": True, "url": "https://generativelanguage.googleapis.com/v1beta/openai"},
    "openrouter": {"label": "OpenRouter", "style": "openai", "key": True, "url": "https://openrouter.ai/api/v1"},
    "ollama": {"label": "Ollama", "style": "ollama", "key": False, "url": "http://localhost:11434"},
    "custom": {"label": "Custom address", "style": "openai", "key": True, "url": ""},
}
OWN_ADDRESS = ("ollama", "custom")  # the only two whose address can be changed
LIMIT_TRIES = 36  # x 10 min: outlasts a 5-hour window
NOT_CHAT = re.compile(r"embed|whisper|tts|dall-e|moderation|image|audio|realtime|transcribe|sora|veo|imagen|aqa", re.I)
# these can decline a request; the server then answers with another model instead of failing
FALLBACK_MODELS = ("claude-fable-5-1", "claude-fable-5-2", "claude-opus-5", "claude-opus-5-5", "claude-opus-5-6", "claude-sonnet-5-5", "claude-sonnet-5-6")


class AIError(RuntimeError):
    """A provider problem in words a person can act on. Never contains a key."""


def _env(kind: str, name: str) -> str:
    return os.getenv(f"AI_{kind}_{name.upper()}", "").strip()


def current() -> str:
    name = os.getenv("AI_PROVIDER") or "claude-cli"
    if name not in PROVIDERS:
        raise AIError(f"unknown AI provider {name!r}, use one of {', '.join(PROVIDERS)}")
    return name


def model(name: str) -> str:
    return os.getenv("CLAUDE_MODEL", "") if name == "claude-cli" else _env("MODEL", name) or PROVIDERS[name].get("model", "")


def address(name: str) -> str:
    return ((_env("URL", name) if name in OWN_ADDRESS else "") or PROVIDERS[name].get("url", "")).rstrip("/")


def has_key(name: str) -> bool:
    return bool(_env("KEY", name))


def check_address(url: str) -> None:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("the address must look like https://example.com/v1")


def _headers(name: str) -> dict:
    url, key = address(name), _env("KEY", name)
    if not url:
        raise AIError(f"{PROVIDERS[name]['label']}: set its address in Settings")
    try:
        check_address(url)
    except ValueError as e:
        raise AIError(str(e))
    if not key:
        return {}
    if urlparse(url).scheme != "https" and urlparse(url).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise AIError("a key is only sent over https, or to this computer: change the address or remove the key")
    return {"Authorization": f"Bearer {key}"}


def _problem(name: str, status: int, detail: str) -> AIError:
    label, key = PROVIDERS[name]["label"], _env("KEY", name)
    if status in (401, 403):  # the body is left out: some providers repeat part of the key in it
        return AIError(f"{label} did not accept the key. Check it in Settings.")
    if status == 429:
        return AIError(f"{label} says: too many requests, or no credit left. Try again later.")
    detail = " ".join((detail.replace(key, "***") if key else detail).split())
    return AIError(f"{label} error {status}: {detail[:300]}")


def _http(name: str, method: str, path: str, **kw) -> dict:
    headers = _headers(name)
    try:
        r = httpx.request(method, address(name) + path, headers=headers, **kw)  # redirects are not followed, so a key stays with its provider
    except httpx.TimeoutException:
        raise AIError(f"{PROVIDERS[name]['label']} took too long to answer")
    except httpx.HTTPError:
        raise AIError(f"cannot reach {PROVIDERS[name]['label']} at {address(name)}. Is it running?")
    if r.status_code != 200:
        raise _problem(name, r.status_code, r.text)
    try:
        return r.json()
    except ValueError:
        raise AIError(f"{PROVIDERS[name]['label']} sent something that is not JSON. Is the address right?")


def _strict(schema):
    """The schema as strict modes want it: closed objects, and no item counts (validate() checks the script itself)."""
    if isinstance(schema, list):
        return [_strict(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: _strict(v) for k, v in schema.items() if k not in ("minItems", "maxItems")}
    return {**out, "additionalProperties": False} if out.get("type") == "object" else out


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0))
    except (AttributeError, ValueError):
        raise AIError(f"the AI sent no usable JSON: {(text or 'empty reply')[:200]}")


def _small_jpeg(image: Path) -> str:
    """Base64 JPEG of at most 1568 px a side: paintings are often far bigger than any model reads."""
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(image), "-frames:v", "1", "-vf",
           "scale='min(1568,iw)':'min(1568,ih)':force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "-"]
    return base64.b64encode(subprocess.run(cmd, capture_output=True, check=True).stdout).decode()


def _cli(name, messages, system, schema, images, wait) -> dict:
    prompt = "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in messages)
    if images:
        prompt += "\n\nFirst use the Read tool to look at every image file: " + ", ".join(i.name for i in images)
    pick = ["--model", model(name)] if model(name) else []  # else your CLI default
    # lean flags: without them every call also sends ~38k tokens of plugins, tools and skills
    claude = shutil.which("claude") or "claude"
    if claude.lower().endswith((".cmd", ".bat")):  # these go through cmd.exe, which breaks long prompts
        raise AIError("this Claude command line came from npm, which does not work here on Windows. Install it with: irm https://claude.ai/install.ps1 | iex")
    cmd = [claude, "-p", prompt, "--system-prompt", system, "--safe-mode", "--tools", "Read" if images else "",
           "--no-session-persistence", "--output-format", "json", *pick]
    for _ in range(LIMIT_TRIES if wait else 1):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=600, cwd=images[0].parent if images else None)
        except FileNotFoundError:
            raise AIError("the Claude command line is not installed. Install it, or pick another AI in Settings.")
        try:
            res = json.loads(out.stdout)
        except json.JSONDecodeError:
            res = {}
        if not is_limited(res):
            break
        if wait:
            print(f"claude usage limit, retrying in 10 min: {res.get('result')}", flush=True)
            time.sleep(600)
    else:
        raise SystemExit("claude usage limit did not clear in 6 h; run it again later to continue") if wait else AIError("your Claude usage limit is reached")
    if out.returncode or res.get("is_error") or not res.get("result"):
        raise AIError(f"claude -p failed: {(out.stdout or out.stderr)[:300]}")
    return _parse(res["result"])


def is_limited(res: dict) -> bool:
    return bool(res.get("is_error")) and (res.get("api_error_status") == 429 or "limit" in str(res.get("result")).lower())


def _anthropic_call(fn):
    """Run fn(client) and turn the SDK's errors into AIError."""
    import anthropic
    try:
        return fn(anthropic.Anthropic(api_key=_env("KEY", "anthropic") or None))  # None = an existing sign-in or ANTHROPIC_API_KEY
    except anthropic.APIStatusError as e:
        raise _problem("anthropic", e.status_code, e.message)
    except anthropic.APIConnectionError:
        raise AIError("cannot reach Anthropic. Check your internet connection.")
    except (anthropic.AnthropicError, TypeError):  # the SDK found no key and no sign-in
        raise AIError("Anthropic needs a key: add one in Settings")


def _anthropic(name, messages, system, schema, images, wait) -> dict:
    messages = [dict(m) for m in messages]
    if images:
        parts = []
        for i, image in enumerate(images):
            parts += [{"type": "text", "text": f"Image {i}: {image.name}"},
                      {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _small_jpeg(image)}}]
        messages[0]["content"] = [*parts, {"type": "text", "text": messages[0]["content"]}]
    extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if model(name) in FALLBACK_MODELS else {}

    def call(client):
        with client.beta.messages.stream(model=model(name), max_tokens=64000, system=system, messages=messages,
                                         output_config={"format": {"type": "json_schema", "schema": _strict(schema)}}, **extra) as stream:
            return stream.get_final_message()

    reply = _anthropic_call(call)
    if reply.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed
        raise AIError(f"Anthropic stopped early: {reply.stop_reason}")
    return _parse(next((b.text for b in reversed(reply.content) if b.type == "text"), ""))


def _openai(name, messages, system, schema, images, wait) -> dict:
    messages = [dict(m) for m in messages]
    if images:
        parts = []
        for i, image in enumerate(images):
            parts += [{"type": "text", "text": f"Image {i}: {image.name}"},
                      {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_small_jpeg(image)}"}}]
        messages[0]["content"] = [*parts, {"type": "text", "text": messages[0]["content"]}]
    body = {"model": model(name), "messages": [{"role": "system", "content": system}, *messages],
            "response_format": {"type": "json_schema", "json_schema": {"name": "reply", "strict": True, "schema": _strict(schema)}}}
    try:
        res = _http(name, "POST", "/chat/completions", json=body, timeout=600)
    except AIError as e:
        if name not in ("custom", "openrouter") or "response_format" not in str(e):
            raise
        del body["response_format"]  # some servers have no JSON mode; the schema is in the prompt too
        res = _http(name, "POST", "/chat/completions", json=body, timeout=600)
    choice = (res.get("choices") or [{}])[0]
    reply = choice.get("message") or {}
    if reply.get("refusal") or choice.get("finish_reason") in ("length", "content_filter"):
        raise AIError(f"{PROVIDERS[name]['label']} stopped early: {reply.get('refusal') or choice['finish_reason']}")
    return _parse(reply.get("content"))


def _ollama_models() -> dict[str, list]:
    """Installed models and what each can do. An older Ollama does not say, which gives an empty list."""
    return {m["name"]: m.get("capabilities") or [] for m in _http("ollama", "GET", "/api/tags", timeout=10).get("models", [])}


def _ollama(name, messages, system, schema, images, wait) -> dict:
    able = _ollama_models().get(model(name), [])
    if images and able and "vision" not in able:
        raise AIError(f"{model(name)} cannot look at images. Pick a model marked 'sees images' in Settings.")
    messages = [dict(m) for m in messages]
    if images:
        messages[0]["content"] = f"Images in order: {', '.join(i.name for i in images)}\n\n{messages[0]['content']}"
        messages[0]["images"] = [_small_jpeg(i) for i in images]
    body = {"model": model(name), "messages": [{"role": "system", "content": system}, *messages], "stream": False, "format": schema,
            "options": {"num_ctx": 32768 if images else 16384},  # Ollama's own default can be 4k, which cuts the prompt silently
            "keep_alive": 0}  # free the memory before voice and render
    if "thinking" in able:
        body["think"] = False
    res = _http(name, "POST", "/api/chat", json=body, timeout=1800)
    if res.get("done_reason") == "length":
        raise AIError("the model ran out of room before it finished. Try a shorter video or another model.")
    return _parse((res.get("message") or {}).get("content"))


def ask(messages: list[dict], system: str, schema: dict, images: list[Path] = (), wait: bool = True) -> dict:
    """Ask the chosen AI for JSON. wait=False fails at once on a Claude usage limit instead of waiting for it to clear."""
    name = current()
    if name != "claude-cli" and not model(name):
        raise AIError(f"pick a model for {PROVIDERS[name]['label']} in Settings")
    system += "\n\nJSON schema:\n" + json.dumps(schema)
    messages = [m for m in messages if m["role"] != "system"]
    talk = {"cli": _cli, "anthropic": _anthropic, "openai": _openai, "ollama": _ollama}[PROVIDERS[name]["style"]]
    return talk(name, messages, system, schema, list(images), wait)


def models(name: str) -> list[dict]:
    """Models this provider offers right now, as {id, vision}. vision is None when the provider does not say."""
    style = PROVIDERS[name]["style"]
    if style == "cli":
        return []
    if style == "ollama":
        return [{"id": m, "vision": "vision" in able if able else None} for m, able in _ollama_models().items()
                if ("completion" in able if able else "embed" not in m)]
    if style == "anthropic":
        return [{"id": m.id, "vision": True} for m in _anthropic_call(lambda client: list(client.models.list()))]
    ids = {str(m.get("id", "")).removeprefix("models/") for m in _http(name, "GET", "/models", timeout=20).get("data", [])}
    return [{"id": i, "vision": None} for i in sorted(ids) if i and not NOT_CHAT.search(i)]
