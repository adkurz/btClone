"""Probe failures redact arbitrary output and release the exact owned process tree."""

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
import pywintypes

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure import process


@pytest.mark.parametrize("fault", ["launch", "stdout", "cancel", "peek", "read"])
def test_probe_fault_closes_owned_tree_and_never_returns_partial_output(
    monkeypatch, fault
):
    closed, killed, waited = [], [], []
    cancel = threading.Event()
    stream = SimpleNamespace(fileno=lambda: 1, close=lambda: closed.append("pipe"))
    child = SimpleNamespace(
        pid=123,
        stdout=None if fault == "stdout" else stream,
        poll=lambda: None,
        kill=lambda: killed.append(123),
        wait=lambda **kwargs: waited.append(123),
    )

    def launch(*args, **kwargs):
        assert kwargs["shell"] is False
        if fault == "launch":
            raise OSError("private process output")
        return child

    class Tree:
        def __init__(self, pid):
            if fault == "cancel":
                cancel.set()

        def close(self):
            closed.append("tree")

    def peek(*args):
        if fault == "peek":
            raise pywintypes.error(5, "PeekNamedPipe", "private process output")
        return b"", 1, 0

    monkeypatch.setattr(process.subprocess, "Popen", launch)
    monkeypatch.setattr(process, "ProcessTree", Tree)
    monkeypatch.setattr(process.msvcrt, "get_osfhandle", lambda *args: 1)
    monkeypatch.setattr(process.win32pipe, "PeekNamedPipe", peek)
    monkeypatch.setattr(
        process.os,
        "read",
        lambda *args: (_ for _ in ()).throw(OSError("private process output")),
    )
    with pytest.raises(OperationError) as failure:
        process.run_probe(Path(sys.executable), (), cancel)
    assert failure.value.issue == (
        Issue.CANCELLED if fault == "cancel" else Issue.CHECK_FAILED
    )
    assert "private" not in str(failure.value)
    assert killed == ([] if fault == "launch" else [123])
    assert waited == killed
    assert ("tree" in closed) == (fault != "launch")
    assert ("pipe" in closed) == (fault not in {"launch", "stdout"})
