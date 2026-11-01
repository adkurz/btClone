"""Real stalled peers/connect races and failure-safe client handle ownership."""

import threading
import time
from types import SimpleNamespace

import pytest
import pywintypes
import win32file
import win32pipe
import winerror

from btclone.infrastructure import activation_pipe
from btclone.infrastructure.instance import SingleInstance


@pytest.mark.integration
@pytest.mark.parametrize("cancel", [False, True])
def test_unresponsive_primary_has_bounded_reply_wait(workspace, cancel):
    first = SingleInstance(workspace)
    second = SingleInstance(workspace)
    accepted, release = threading.Event(), threading.Event()

    def blocked_callback():
        accepted.set()
        if cancel:
            second.stop.set()
        # Even an unfixed client cannot strand this regression indefinitely.
        release.wait(6)

    first.listen(blocked_callback)
    started = time.monotonic()
    try:
        assert second.activate() is False
        assert accepted.is_set(), "The peer must really accept the request"
        assert time.monotonic() - started < (1.5 if cancel else 4.5)
    finally:
        release.set()
        second.close()
        first.close()
    assert not first.thread.is_alive()


@pytest.mark.integration
def test_client_connected_before_connect_call_is_dispatched(workspace, monkeypatch):
    first = SingleInstance(workspace)
    second = SingleInstance(workspace)
    opened, delivered = threading.Event(), threading.Event()
    real_open, real_connect = win32file.CreateFile, win32pipe.ConnectNamedPipe
    returned = []

    def open_client(name, *args):
        handle = real_open(name, *args)
        if name == first.pipe_name:
            opened.set()
        return handle

    def connect(pipe, pending):
        assert opened.wait(2)
        result = real_connect(pipe, pending)
        returned.append(result)
        return result

    monkeypatch.setattr(win32file, "CreateFile", open_client)
    monkeypatch.setattr(win32pipe, "ConnectNamedPipe", connect)
    first.listen(delivered.set)
    try:
        assert second.activate()
        assert delivered.wait(1)
        assert returned[0] == winerror.ERROR_PIPE_CONNECTED
        assert not first.failed.is_set()
    finally:
        second.close()
        first.close()


@pytest.mark.parametrize(
    "fault", ["mode", "transaction", "result", "timeout", "cancel"]
)
def test_failed_exchange_releases_owned_handles_and_cancels_only_pending_io(
    monkeypatch, fault
):
    closed, cancelled = [], []
    pipe = SimpleNamespace(Close=lambda: closed.append("pipe"))
    event = SimpleNamespace(Close=lambda: closed.append("event"))
    stop = threading.Event()
    clock = [0.0]

    def fail():
        raise pywintypes.error(109, "Pipe", "fixture")

    def mode(*args):
        if fault == "mode":
            fail()

    def transaction(handle, message, buffer, pending):
        assert handle is pipe and message == b"ACTIVATE"
        if fault == "transaction":
            fail()
        if fault == "cancel":
            stop.set()
        return (
            winerror.ERROR_IO_PENDING if fault in {"timeout", "cancel"} else 0
        ), buffer

    def result(*args):
        fail()

    def wait(handle, milliseconds):
        if milliseconds == 1000:
            return activation_pipe.win32event.WAIT_OBJECT_0
        clock[0] += milliseconds / 1000
        return 258

    monkeypatch.setattr(activation_pipe.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(win32file, "CreateFile", lambda *args: pipe)
    monkeypatch.setattr(win32pipe, "SetNamedPipeHandleState", mode)
    monkeypatch.setattr(win32pipe, "TransactNamedPipe", transaction)
    monkeypatch.setattr(activation_pipe.win32event, "CreateEvent", lambda *args: event)
    monkeypatch.setattr(activation_pipe.pywintypes, "OVERLAPPED", SimpleNamespace)
    monkeypatch.setattr(win32file, "GetOverlappedResult", result)
    monkeypatch.setattr(win32file, "CancelIo", lambda handle: cancelled.append(handle))
    monkeypatch.setattr(activation_pipe.win32event, "WaitForSingleObject", wait)
    assert activation_pipe.exchange("fixture", b"ACTIVATE", stop, timeout=0.1) is None
    assert closed == (["pipe"] if fault == "mode" else ["event", "pipe"])
    assert cancelled == ([pipe] if fault in {"timeout", "cancel"} else [])


@pytest.mark.integration
@pytest.mark.parametrize("reply", [b"NO", b"O", b"X" * 40, b"OK"])
def test_only_exact_complete_acknowledgement_is_accepted(workspace, monkeypatch, reply):
    first = SingleInstance(workspace)
    second = SingleInstance(workspace)
    real_write = win32file.WriteFile

    def write(pipe, value, pending):
        assert value == b"OK"
        return real_write(pipe, reply, pending)

    monkeypatch.setattr(win32file, "WriteFile", write)
    first.listen(lambda: None)
    try:
        assert second.activate() == (reply == b"OK")
    finally:
        second.close()
        first.close()


@pytest.mark.parametrize("cancel_error", [False, True])
def test_late_cancel_retains_buffers_and_blocks_more_allocations(
    monkeypatch, cancel_error
):
    from btclone.domain.models import OperationError

    closed, opens = [], []
    pipe = SimpleNamespace(Close=lambda: closed.append("pipe"))
    event = SimpleNamespace(Close=lambda: closed.append("event"))
    stop = threading.Event()
    complete = [False]

    def open_pipe(*args):
        opens.append(True)
        return pipe

    def transact(handle, message, buffer, pending):
        stop.set()
        return winerror.ERROR_IO_PENDING, buffer

    def cancel(*args):
        if cancel_error:
            raise pywintypes.error(5, "CancelIo", "fixture")

    monkeypatch.setattr(activation_pipe, "_retained", None)
    monkeypatch.setattr(win32file, "CreateFile", open_pipe)
    monkeypatch.setattr(win32pipe, "SetNamedPipeHandleState", lambda *args: None)
    monkeypatch.setattr(win32pipe, "TransactNamedPipe", transact)
    monkeypatch.setattr(activation_pipe.win32event, "CreateEvent", lambda *args: event)
    monkeypatch.setattr(activation_pipe.pywintypes, "OVERLAPPED", SimpleNamespace)
    monkeypatch.setattr(win32file, "CancelIo", cancel)
    monkeypatch.setattr(
        activation_pipe.win32event,
        "WaitForSingleObject",
        lambda *args: 0 if complete[0] else 258,
    )
    if cancel_error:
        assert activation_pipe.exchange("fixture", b"ACTIVATE", stop) is None
    else:
        with pytest.raises(OperationError):
            activation_pipe.exchange("fixture", b"ACTIVATE", stop)
    retained = activation_pipe._retained
    assert retained and retained.message == b"ACTIVATE" and len(retained.buffer) == 16
    assert not closed
    assert activation_pipe.exchange("fixture", b"ACTIVATE", stop) is None
    assert len(opens) == 1 and activation_pipe._retained is retained
    complete[0] = True
    assert activation_pipe.exchange("fixture", b"ACTIVATE", stop) is None
    assert closed == ["event", "pipe"] and activation_pipe._retained is None
    assert len(opens) == 1


def test_concurrent_activation_does_not_allocate_a_second_request(monkeypatch):
    def forbidden(*args):
        pytest.fail("A concurrent exchange allocated a second native request")

    monkeypatch.setattr(win32file, "CreateFile", forbidden)
    activation_pipe._guard.acquire()
    try:
        assert (
            activation_pipe.exchange("fixture", b"ACTIVATE", threading.Event()) is None
        )
    finally:
        activation_pipe._guard.release()


def test_unexpected_native_wait_result_cancels_before_releasing_buffers(monkeypatch):
    from btclone.domain.models import Issue, OperationError

    closed, cancelled = [], []
    pipe = SimpleNamespace(Close=lambda: closed.append("pipe"))
    event = SimpleNamespace(Close=lambda: closed.append("event"))
    monkeypatch.setattr(win32file, "CreateFile", lambda *args: pipe)
    monkeypatch.setattr(win32pipe, "SetNamedPipeHandleState", lambda *args: None)
    monkeypatch.setattr(
        win32pipe, "TransactNamedPipe", lambda *args: (winerror.ERROR_IO_PENDING, None)
    )
    monkeypatch.setattr(activation_pipe.win32event, "CreateEvent", lambda *args: event)
    monkeypatch.setattr(activation_pipe.pywintypes, "OVERLAPPED", SimpleNamespace)
    monkeypatch.setattr(win32file, "CancelIo", lambda handle: cancelled.append(handle))
    monkeypatch.setattr(
        activation_pipe.win32event,
        "WaitForSingleObject",
        lambda handle, timeout: 0 if timeout == 1000 else 0xFFFFFFFF,
    )
    with pytest.raises(OperationError) as failure:
        activation_pipe.exchange("fixture", b"ACTIVATE", threading.Event())
    assert failure.value.issue == Issue.ACTIVATION
    assert cancelled == [pipe] and closed == ["event", "pipe"]
    assert activation_pipe._retained is None
