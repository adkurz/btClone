import sys
import threading
from pathlib import Path

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.process import probe_environment, run_probe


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
