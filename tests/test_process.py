import subprocess
import sys
import threading
from pathlib import Path

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.process import checked_command, probe_environment, run_probe


def test_windows_command_limit_includes_quotes_surrogate_pairs_and_terminator():
    args = [r"C:\Program Files\rclone.exe", "copy", 'remote:a "b" 🦉', "remote:dst"]
    units = len(subprocess.list2cmdline(args).encode("utf-16-le")) // 2
    args[-1] += "x" * (32_766 - units)
    assert checked_command(args) == args
    args[-1] += "x"
    with pytest.raises(OperationError, match="command_too_long"):
        checked_command(args)


def test_probe_rejects_long_arguments_before_spawn(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: pytest.fail("spawned"))
    with pytest.raises(OperationError, match="command_too_long"):
        run_probe(Path(sys.executable), ("x" * 17_000, "y" * 17_000), threading.Event())


def test_environment_has_no_inherited_secret_or_command(monkeypatch):
    for name in (
        "RCLONE_CONFIG_PASS",
        "RCLONE_PASSWORD_COMMAND",
        "RCLONE_RC_NO_AUTH",
        "RCLONE_CONFIG",
        "RCLONE_CONFIG_REMOTE_PASS",
        "PATH",
    ):
        monkeypatch.setenv(name, "sensitive-canary")
    assert "sensitive-canary" not in probe_environment().values()


@pytest.mark.integration
@pytest.mark.parametrize(
    "code,timeout,cap,expected",
    [
        ("import time;time.sleep(10)", 0.1, 32768, Issue.TIMEOUT),
        ("print('x'*40000)", 2, 128, Issue.OUTPUT_LIMIT),
        ("raise SystemExit(1)", 2, 32768, Issue.VERSION),
    ],
)
def test_real_process_bounds(code, timeout, cap, expected):
    with pytest.raises(OperationError) as error:
        run_probe(
            Path(sys.executable),
            ("-c", code),
            threading.Event(),
            timeout=timeout,
            output_limit=cap,
        )
    assert error.value.issue == expected


@pytest.mark.integration
def test_real_probe_can_read_stdout_without_stderr():
    output = run_probe(
        Path(sys.executable),
        ("-c", "import sys; sys.stderr.write('diagnostic'); sys.stdout.write('key')"),
        threading.Event(),
        output_limit=3,
        merge_stderr=False,
    )
    assert output == b"key"


def test_cancel_before_launch():
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(OperationError) as error:
        run_probe(Path(sys.executable), ("-c", "pass"), cancel)
    assert error.value.issue == Issue.CANCELLED


def test_relative_launch_refused():
    with pytest.raises(OperationError):
        run_probe(Path("python.exe"), (), threading.Event())
