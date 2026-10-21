"""Actual source composition: quiet duplicate login and hidden activation pipe."""

import os
import subprocess
import sys
import time

import pytest


@pytest.mark.native
def test_second_login_is_quiet_and_explicit_launch_restores_hidden_instance(workspace):
    code = """
from pathlib import Path
import btclone.main as entry
original = entry.MainFrame
def frame(translation, language):
    value = original(translation, language)
    activate = value.activate
    def restore():
        Path(marker).write_text('user activation', encoding='utf-8')
        activate()
    value.activate = restore
    return value
entry.MainFrame = frame
import sys
marker = sys.argv.pop(1)
result = entry.main()
assert not any(name.startswith('keyring') for name in sys.modules)
raise SystemExit(result)
"""
    marker = workspace / "activated.txt"
    environment = dict(os.environ, PATH="")
    first = subprocess.Popen(
        [
            sys.executable,
            "-c",
            code,
            str(marker),
            "--login",
            "--state-dir",
            str(workspace),
            "--smoke-seconds",
            "7",
        ],
        env=environment,
    )
    try:
        deadline = time.monotonic() + 5
        log = workspace / "activity.jsonl"
        while not log.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert log.exists()
        base = [sys.executable, "-m", "btclone", "--state-dir", str(workspace)]
        subprocess.run([*base, "--login"], env=environment, check=True, timeout=10)
        assert not marker.exists()
        subprocess.run(base, env=environment, check=True, timeout=10)
        deadline = time.monotonic() + 3
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert marker.read_text() == "user activation"
        assert first.wait(timeout=12) == 0
    finally:
        if first.poll() is None:
            first.kill()
            first.wait(timeout=3)
