import hashlib
import subprocess
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from struffle import publish, setup


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in (".env.example", "channels.example.toml"):
        (tmp_path / name).write_text((setup.ROOT / name).read_text())
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    monkeypatch.setattr(setup, "MODELS", tmp_path / "models")
    monkeypatch.setattr(setup, "DOWNLOADS", {"m.bin": ("https://x/m.bin", 4, hashlib.sha256(b"good").hexdigest())})
    return tmp_path


def serve(monkeypatch, body):
    @contextmanager
    def stream(*a, **kw):
        yield SimpleNamespace(raise_for_status=lambda: None, iter_bytes=lambda n: iter([body]))
    monkeypatch.setattr(setup.httpx, "stream", stream)


def test_setup_fills_gaps_and_never_overwrites(home, monkeypatch):
    serve(monkeypatch, b"good")
    ran = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, cwd, **kw: ran.append((cwd.name, cmd[1])))
    monkeypatch.setattr(setup.shutil, "which", lambda x: f"/bin/{x}")
    (home / ".env").write_text("MINE=1\n")
    setup.run(log=lambda *a: None)
    assert (home / ".env").read_text() == "MINE=1\n" and (home / "channels.toml").exists() and (home / "models" / "m.bin").read_bytes() == b"good"
    assert ran == [("remotion", "ci"), ("ui", "ci"), ("ui", "run")]
    serve(monkeypatch, b"new!")
    (home / "channels.toml").write_text("# mine\n")
    setup.run(log=lambda *a: None)
    assert (home / "models" / "m.bin").read_bytes() == b"good" and (home / "channels.toml").read_text() == "# mine\n"


@pytest.mark.parametrize("body", [b"goo", b"evil"])
def test_a_broken_download_leaves_nothing(home, monkeypatch, body):
    serve(monkeypatch, body)
    with pytest.raises(RuntimeError, match="did not download correctly"):
        setup.download("m.bin")
    assert list((home / "models").iterdir()) == []


def test_the_example_channels_file_is_valid(monkeypatch):
    monkeypatch.setattr(publish, "CHANNELS", setup.ROOT / "channels.example.toml")
    channels = publish.load_channels()
    assert channels and publish.channel_for("short") in channels and publish.channel_for("anything") == next(iter(channels))
    monkeypatch.setattr(publish, "CHANNELS", setup.ROOT / "no-such-file.toml")
    assert publish.load_channels() == {} and publish.channel_for("short") == ""
