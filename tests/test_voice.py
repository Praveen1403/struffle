import os
import subprocess
import sys


def test_the_voice_engine_never_reports_usage():
    """In a fresh Python: the setting must be there before the engine loads, or it does nothing."""
    code = ("import builtins, os\nreal, seen = builtins.__import__, []\n"
            "def spy(name, *a, **kw):\n    if name.split('.')[0] in ('onnxruntime', 'kokoro_onnx'): seen.append(os.environ.get('ORT_DISABLE_TELEMETRY'))\n    return real(name, *a, **kw)\n"
            "builtins.__import__ = spy\nimport struffle.voice\nassert seen and set(seen) == {'1'}, seen")
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    subprocess.run([sys.executable, "-c", code], check=True, env=env)
