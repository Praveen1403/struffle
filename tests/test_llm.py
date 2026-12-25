import base64
import json
import os
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from struffle import api, llm, make, script, worker
from struffle.llm import AIError, ask

SCHEMA = {"type": "object", "properties": {"tags": {"type": "array", "minItems": 3, "items": {"type": "object", "properties": {}}}}, "required": ["tags"]}
SAY = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "{}"}, {"role": "user", "content": "again"}]
KEY = "sk-very-secret-123"


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    """No AI settings from this computer, and a .env in a temp folder."""
    for k in list(make.os.environ):
        if k.startswith(("AI_", "CHANNEL_", "ANTHROPIC_")) or k in ("CLAUDE_MODEL", "PEXELS_API_KEY"):
            monkeypatch.delenv(k)
    monkeypatch.setattr(make, "ROOT", tmp_path)
    before = dict(make.os.environ)
    yield
    make.os.environ.clear()  # save_env writes to the real environment
    make.os.environ.update(before)


def use(monkeypatch, name, model="m", key=KEY, **more):
    monkeypatch.setenv("AI_PROVIDER", name)
    monkeypatch.setenv(f"AI_MODEL_{name.upper()}", model)
    if key:
        monkeypatch.setenv(f"AI_KEY_{name.upper()}", key)
    for k, v in more.items():
        monkeypatch.setenv(f"AI_{k.upper()}_{name.upper()}", v)


@pytest.fixture
def web(monkeypatch):
    """Records every request; `web.replies` are handed out in order (the last one repeats)."""
    box = SimpleNamespace(sent=[], replies=[])

    def request(method, url, headers=None, json=None, timeout=None):
        box.sent.append(SimpleNamespace(method=method, url=url, headers=headers, json=json and dict(json)))
        r = box.replies.pop(0) if len(box.replies) > 1 else box.replies[0]
        if isinstance(r, Exception):
            raise r
        return httpx.Response(r[0], json=r[1])

    monkeypatch.setattr(llm.httpx, "request", request)
    return box


def chat(text, finish="stop"):
    return 200, {"choices": [{"message": {"content": text}, "finish_reason": finish}]}


@pytest.mark.parametrize("name,host", [("openai", "https://api.openai.com/v1"), ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai"), ("openrouter", "https://openrouter.ai/api/v1")])
def test_openai_style_request_and_reply(monkeypatch, web, name, host):
    use(monkeypatch, name)
    web.replies = [chat('Sure: {"tags": []}')]
    assert ask(SAY, "SYS", SCHEMA) == {"tags": []}
    r = web.sent[0]
    assert r.url == f"{host}/chat/completions" and r.headers == {"Authorization": f"Bearer {KEY}"} and r.json["model"] == "m"
    assert [m["role"] for m in r.json["messages"]] == ["system", "user", "assistant", "user"] and "JSON schema" in r.json["messages"][0]["content"]
    sent = r.json["response_format"]["json_schema"]["schema"]
    assert sent["additionalProperties"] is False and sent["properties"]["tags"] == {"type": "array", "items": {"type": "object", "properties": {}, "additionalProperties": False}}


def test_images_go_along_as_small_jpegs(monkeypatch, web, tmp_path):
    monkeypatch.setattr(llm, "_small_jpeg", lambda p: base64.b64encode(p.name.encode()).decode())
    pics = [tmp_path / "a.jpg", tmp_path / "b.jpg"]
    use(monkeypatch, "openai")
    web.replies = [chat("{}")]
    ask(SAY[:1], "S", SCHEMA, images=pics)
    parts = web.sent[0].json["messages"][1]["content"]
    assert [p["type"] for p in parts] == ["text", "image_url"] * 2 + ["text"] and parts[1]["image_url"]["url"] == "data:image/jpeg;base64,YS5qcGc="
    use(monkeypatch, "ollama", "see", None)
    web.replies = [(200, {"models": [{"name": "see", "capabilities": ["completion", "vision", "thinking"]}, {"name": "blind", "capabilities": ["completion"]}]}), (200, {"message": {"content": "{}"}})]
    ask(SAY[:1], "S", SCHEMA, images=pics)
    body = web.sent[-1].json
    assert body["messages"][1]["images"] == ["YS5qcGc=", "Yi5qcGc="] and body["format"] == SCHEMA and body["keep_alive"] == 0 and body["think"] is False and body["options"]["num_ctx"] == 32768
    monkeypatch.setenv("AI_MODEL_OLLAMA", "blind")
    web.replies = [(200, {"models": [{"name": "blind", "capabilities": ["completion"]}]})]
    with pytest.raises(AIError, match="cannot look at images"):
        ask(SAY[:1], "S", SCHEMA, images=pics)


@pytest.mark.parametrize("reply,words", [
    ((401, {"error": f"Incorrect API key {KEY}"}), "did not accept the key"), ((429, {}), "too many requests"), ((400, {"error": f"bad {KEY}"}), r"error 400.*\*\*\*"),
    (chat('{"a": 1', "length"), "stopped early: length"), (chat("no json here"), "no usable JSON"), (chat(None), "no usable JSON"),
    (httpx.ConnectError("x"), "cannot reach OpenAI"), (httpx.ReadTimeout("x"), "took too long")])
def test_problems_are_plain_and_never_show_the_key(monkeypatch, web, reply, words):
    use(monkeypatch, "openai")
    web.replies = [reply]
    with pytest.raises(AIError, match=words) as e:
        ask(SAY, "S", SCHEMA)
    assert KEY not in str(e.value)


def test_a_server_without_json_mode_gets_a_second_try(monkeypatch, web):
    use(monkeypatch, "custom", key=None, url="http://localhost:1234/v1")
    web.replies = [(400, {"error": "response_format is not supported"}), chat('{"tags": []}')]
    assert ask(SAY, "S", SCHEMA) == {"tags": []} and "response_format" not in web.sent[1].json and web.sent[0].headers == {}


def test_a_key_never_travels_over_plain_http(monkeypatch, web):
    use(monkeypatch, "custom", url="http://192.168.1.5/v1")
    with pytest.raises(AIError, match="only sent over https"):
        ask(SAY, "S", SCHEMA)
    assert web.sent == []


def test_anthropic_uses_the_sdk(monkeypatch):
    seen = {}

    class Stream:
        def __init__(self, **kw):
            seen.update(kw)
        __enter__ = lambda self: self
        __exit__ = lambda self, *a: None
        get_final_message = lambda self: SimpleNamespace(stop_reason=seen["stop"], content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text='{"tags": []}')])

    import anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: seen.update(key=api_key) or SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=Stream))))
    use(monkeypatch, "anthropic", "")
    seen["stop"] = "end_turn"
    assert ask(SAY, "S", SCHEMA) == {"tags": []}
    assert seen["model"] == "claude-opus-5-6" and seen["key"] == KEY and seen["fallbacks"] == "default" and seen["output_config"]["format"]["schema"]["additionalProperties"] is False
    seen["stop"] = "refusal"
    with pytest.raises(AIError, match="refusal"):
        ask(SAY, "S", SCHEMA)


def test_the_claude_command_line_stays_the_default(monkeypatch, tmp_path):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw["cwd"]))
        return SimpleNamespace(stdout=json.dumps(out), stderr="", returncode=0)

    monkeypatch.setattr(llm.subprocess, "run", run)
    out = {"result": '{"tags": []}'}
    assert ask(SAY, "S", SCHEMA, images=[tmp_path / "a.jpg"]) == {"tags": []}
    cmd, cwd = calls[0]
    assert "claude" in cmd[0] and "Read" in cmd and "a.jpg" in cmd[2] and cwd == tmp_path and "--model" not in cmd
    out = {"is_error": True, "result": "usage limit reached"}
    with pytest.raises(AIError, match="limit"):
        ask(SAY, "S", SCHEMA, wait=False)


def test_model_lists_leave_out_what_cannot_write(monkeypatch, web):
    use(monkeypatch, "gemini")
    web.replies = [(200, {"data": [{"id": "models/gemini-x"}, {"id": "models/text-embedding-1"}]})]
    assert llm.models("gemini") == [{"id": "gemini-x", "vision": None}]
    web.replies = [(200, {"models": [{"name": "nomic-embed-text", "capabilities": ["embedding"]}, {"name": "q", "capabilities": ["completion"]}, {"name": "old"}]})]
    assert llm.models("ollama") == [{"id": "q", "vision": False}, {"id": "old", "vision": None}]


def test_the_prompt_names_the_channel_from_settings(monkeypatch):
    assert script.system_prompt().startswith("You write YouTube Shorts scripts for a friendly channel")
    monkeypatch.setenv("CHANNEL_NAME", "Tiny Science")
    monkeypatch.setenv("CHANNEL_ABOUT", "a calm channel about how things work.")
    assert script.system_prompt().splitlines()[0] == 'You write YouTube Shorts scripts for "Tiny Science", a calm channel about how things work.'


def test_settings_save_to_env_and_never_return_a_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# my notes\nVOICE=af_heart\nPEXELS_API_KEY=old  # free\n", encoding="utf-8")
    client = TestClient(api.app, base_url="http://127.0.0.1")
    r = client.put("/settings", json={"provider": "openai", "model": "gpt", "key": KEY, "pexels_key": "pex-secret", "channel_handle": "@me"})
    now = {p["name"]: p for p in r.json()["providers"]}["openai"]
    assert r.status_code == 200 and now["has_key"] and now["model"] == "gpt" and r.json()["provider"] == "openai" and r.json()["channel"]["handle"] == "@me"
    assert KEY not in r.text + client.get("/settings").text and "pex-secret" not in r.text
    assert env.read_text(encoding="utf-8") == f"# my notes\nVOICE=af_heart\nCHANNEL_HANDLE=@me\nAI_PROVIDER=openai\nAI_MODEL_OPENAI=gpt\nAI_KEY_OPENAI={KEY}\nPEXELS_API_KEY=pex-secret\n"
    assert os.name == "nt" or env.stat().st_mode & 0o777 == 0o600  # Windows keeps other users out of your folder instead
    client.put("/settings", json={"key": ""})
    assert "AI_KEY_OPENAI" not in env.read_text(encoding="utf-8") and not llm.has_key("openai")
    client.put("/settings", json={"provider": "gemini", "key": KEY})
    assert client.put("/settings", json={"provider": "openai", "key": ""}).json()["provider"] == "gemini"  # removing a key does not switch the AI
    for bad in ({"key": "a\nAI_PROVIDER=x"}, {"key": "x" * 501}, {"provider": "nope"}, {"address": "https://evil.example"}, {"provider": "ollama", "key": "k"}, {"provider": "custom", "address": "file:///etc"}):
        r = client.put("/settings", json=bad)
        assert r.status_code == 422 and "xxxx" not in r.text, bad
    assert "evil" not in env.read_text(encoding="utf-8")


def test_a_new_address_drops_the_saved_key():
    client = TestClient(api.app, base_url="http://127.0.0.1")
    client.put("/settings", json={"provider": "custom", "address": "https://one.example/v1", "key": KEY})
    client.put("/settings", json={"address": "https://one.example/v1/", "model": "m"})
    assert llm.has_key("custom")
    client.put("/settings", json={"address": "https://two.example/v1"})
    assert not llm.has_key("custom") and llm.address("custom") == "https://two.example/v1"


def test_ai_routes_report_problems(monkeypatch, web):
    client = TestClient(api.app, base_url="http://127.0.0.1")
    use(monkeypatch, "openai")
    web.replies = [(401, {"error": KEY})]
    r = client.post("/ai/test")
    assert r.status_code == 502 and "did not accept the key" in r.text and KEY not in r.text
    assert client.get("/ai/models", params={"provider": "openai"}).status_code == 502 and client.get("/ai/models", params={"provider": "x"}).status_code == 404
    web.replies = [chat('{"ok": true}')]
    assert client.post("/ai/test").json() == {"ok": True, "provider": "openai", "model": "m"}


def test_the_worker_survives_a_claude_limit(monkeypatch):
    seen = {}
    monkeypatch.setattr(worker.db, "claim_next", lambda: {"id": 1, "job_dir": "x", "template": "short", "params": {}})
    monkeypatch.setattr(worker.db, "update", lambda job, **kw: seen.update(kw))
    monkeypatch.setattr(worker.templates, "run", lambda *a: (_ for _ in ()).throw(SystemExit("limit did not clear")))
    assert worker.run_next() and seen["status"] == "failed" and "did not clear" in seen["error"]
