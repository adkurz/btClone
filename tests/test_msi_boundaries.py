"""Installer observation faults never justify success, a retry or process killing."""

import ctypes as c
import json
import threading
from pathlib import Path

import pytest
from native_faults import library
from test_msi_launch import adapters

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure import msi, msi_process


@pytest.mark.parametrize("initialized", [-1, 0, 1])
def test_shell_com_ownership_and_initialization_failure(monkeypatch, initialized):
    closed = []
    ole = library(
        CoInitializeEx=lambda *args: initialized,
        CoUninitialize=lambda: closed.append(True),
    )
    monkeypatch.setattr(msi.c, "WinDLL", lambda *args, **kwargs: ole)
    if initialized < 0:
        with pytest.raises(OperationError), msi.shell_apartment():
            pytest.fail("COM failure must not enter shell scope")
        assert closed == []
    else:
        with pytest.raises(RuntimeError), msi.shell_apartment():
            raise RuntimeError("failure inside apartment")
        assert closed == [True]


def test_invalid_system_directory_and_boot_reply_fail_closed(monkeypatch):
    kernel = library(GetSystemDirectoryW=lambda *args: 0)
    monkeypatch.setattr(msi.c, "WinDLL", lambda *args, **kwargs: kernel)
    with pytest.raises(OperationError) as failure:
        msi.system_directory()
    assert failure.value.issue == Issue.INSTALLER
    monkeypatch.setattr(msi, "system_directory", lambda: Path("C:/Windows/System32"))
    for raw in (b"invalid", b"\xff"):
        monkeypatch.setattr(msi, "run_probe", lambda *args, raw=raw, **kwargs: raw)
        with pytest.raises(OperationError) as failure:
            msi.boot_identity(threading.Event())
        assert failure.value.issue == Issue.OUTCOME_UNKNOWN


@pytest.mark.parametrize(
    "fault", ["missing", "access", "reused_pid", "bad_wait", "running"]
)
def test_process_observation_never_controls_arbitrary_process(monkeypatch, fault):
    closed = []

    def open_process(*args):
        c.set_last_error(87 if fault == "missing" else 5)
        return 0 if fault in {"missing", "access"} else 9

    kernel = library(
        OpenProcess=open_process,
        CloseHandle=lambda handle: closed.append(handle) or True,
        WaitForSingleObject=lambda *args: 99 if fault == "bad_wait" else 258,
    )
    monkeypatch.setattr(msi.c, "WinDLL", lambda *args, **kwargs: kernel)
    monkeypatch.setattr(
        msi,
        "process_identity",
        lambda handle: "different" if fault == "reused_pid" else "known",
    )
    if fault in {"access", "bad_wait"}:
        with pytest.raises(OperationError) as failure:
            msi.installer_running(123, "known")
        assert failure.value.issue == Issue.OUTCOME_UNKNOWN
    else:
        assert msi.installer_running(123, "known") == (fault == "running")
    assert closed == ([] if fault in {"missing", "access"} else [9])


def test_failed_creation_time_is_not_process_identity(monkeypatch):
    kernel = library(GetProcessTimes=lambda *args: False)
    monkeypatch.setattr(msi.c, "WinDLL", lambda *args, **kwargs: kernel)
    with pytest.raises(OperationError) as failure:
        msi.process_identity(1)
    assert failure.value.issue == Issue.OUTCOME_UNKNOWN


@pytest.mark.parametrize(
    "fault",
    [
        "cancel_before",
        "no_handle",
        "exit_read",
        "wait",
        "cancel_after",
        "deadline",
        "launch_error",
    ],
)
def test_installer_launch_unknown_outcomes_preserve_observation_and_close_handle(
    monkeypatch, fault
):
    observed = adapters(monkeypatch)
    native = msi.c.WinDLL
    cancel = threading.Event()
    waiting, started = [], []

    def load(name, **kwargs):
        result = native(name, **kwargs)
        if name == "shell32" and fault == "no_handle":
            result.ShellExecuteExW.function = lambda pointer: True
        elif name == "shell32" and fault == "launch_error":

            def failed(pointer):
                c.set_last_error(5)
                return False

            result.ShellExecuteExW.function = failed
        elif name == "kernel32":
            if fault == "exit_read":
                result.GetExitCodeProcess.function = lambda *args: False
            elif fault in {"wait", "cancel_after", "deadline"}:
                result.WaitForSingleObject.function = lambda *args: (
                    99 if fault == "wait" else 258
                )
        return result

    monkeypatch.setattr(msi.c, "WinDLL", load)
    if fault == "cancel_before":
        cancel.set()

    def launched(pid, identity):
        started.append((pid, identity))
        if fault == "cancel_after":
            cancel.set()

    with pytest.raises(OperationError) as failure:
        msi.launch_msi(
            Path("C:/fixture/not-executed.msi"),
            launched,
            cancel,
            lambda: waiting.append(True),
            deadline_seconds=0 if fault == "deadline" else 1200,
        )
    expected = (
        Issue.CANCELLED
        if fault == "cancel_before"
        else Issue.INSTALLER
        if fault == "launch_error"
        else Issue.OUTCOME_UNKNOWN
    )
    assert failure.value.issue == expected
    assert ("closed" in observed) == (
        fault not in {"cancel_before", "no_handle", "launch_error"}
    )
    assert waiting == ([True] if fault == "cancel_after" else [])


@pytest.mark.parametrize(
    "reply",
    [
        b"invalid",
        b"[]",
        b'{"code":true}',
        b"{}",
        b'{"issue":null}',
        b'{"issue":"invalid"}',
    ],
)
def test_malformed_launch_helper_outcome_retains_unknown(monkeypatch, tmp_path, reply):
    monkeypatch.setattr(msi_process, "run_probe", lambda *args, **kwargs: reply)
    with pytest.raises(OperationError) as failure:
        msi_process.run_installer(tmp_path, "fixture", threading.Event())
    assert failure.value.issue == Issue.OUTCOME_UNKNOWN


def test_windowed_launch_helper_uses_exact_state_and_outcome(monkeypatch, tmp_path):
    calls = []

    def run(executable, args, cancel, **kwargs):
        calls.append(args)
        return json.dumps({"code": 3010}).encode()

    monkeypatch.setattr(msi_process.sys, "frozen", True, raising=False)
    monkeypatch.setattr(msi_process, "run_probe", run)
    assert msi_process.run_installer(tmp_path, "fixture", threading.Event()) == 3010
    assert calls == [("--launch-installer", str(tmp_path), "fixture")]
