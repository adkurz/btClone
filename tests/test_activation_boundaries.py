"""Activation faults do not dispatch commands or retain owned pipe/event handles."""

import pytest
import pywintypes
import winerror
from native_faults import library

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import instance as activation


def test_unknown_session_never_creates_global_activation_objects(
    workspace, monkeypatch
):
    kernel = library(ProcessIdToSessionId=lambda *args: False)
    monkeypatch.setattr(activation.ctypes, "WinDLL", lambda *args, **kwargs: kernel)
    with pytest.raises(OperationError) as failure:
        activation.SingleInstance(workspace)
    assert failure.value.issue == Issue.ACTIVATION


@pytest.mark.parametrize("fault", ["fatal", "retry", "deadline"])
def test_activation_failure_and_deadline_return_false(workspace, monkeypatch, fault):
    instance = activation.SingleInstance(workspace)
    calls = []

    def call(*args):
        calls.append(args)
        raise pywintypes.error(5 if fault == "fatal" else 2, "Pipe", "fixture")

    from btclone.infrastructure import activation_pipe

    monkeypatch.setattr(activation_pipe.win32file, "CreateFile", call)
    ticks = iter((0, 0 if fault != "deadline" else 4, 4))
    monkeypatch.setattr(activation.time, "monotonic", lambda: next(ticks, 4))
    try:
        assert instance.activate() is False
        assert bool(calls) == (fault != "deadline")
    finally:
        instance.close()


@pytest.mark.parametrize(
    "fault",
    [
        "connect",
        "connected_early",
        "connected_immediately",
        "cancel_connect",
        "read",
        "cancel_read",
        "pending_write",
        "disconnect",
        "disconnect_known",
    ],
)
def test_listener_fault_closes_pipe_events_without_unauthorized_dispatch(
    workspace, monkeypatch, fault
):
    instance = activation.SingleInstance(workspace)
    closed, cancelled, delivered = [], [], []

    class Handle:
        def __init__(self, name):
            self.name = name

        def Close(self):
            closed.append(self.name)

    pipe = Handle("pipe")

    class Worker:
        def __init__(self, *, target, **kwargs):
            self.target = target

        def start(self):
            self.target()

        def join(self, **kwargs):
            return None

        def is_alive(self):
            return False

    def connect(*args):
        if fault == "connect":
            raise pywintypes.error(5, "Connect", "fixture")
        if fault == "connected_early":
            return winerror.ERROR_PIPE_CONNECTED
        if fault == "connected_immediately":
            return 0
        if fault == "cancel_connect":
            instance.stop.set()
        return winerror.ERROR_IO_PENDING

    def read(pipe, buffer, pending):
        if fault == "read":
            raise pywintypes.error(5, "Read", "fixture")
        if fault == "cancel_read":
            instance.stop.set()
            return winerror.ERROR_IO_PENDING, None
        buffer[:8] = b"ACTIVATE"
        return 0, None

    def callback():
        delivered.append(True)
        instance.stop.set()

    def disconnect(*args):
        if fault in {"disconnect", "disconnect_known"}:
            raise pywintypes.error(
                5 if fault == "disconnect" else 233, "Disconnect", "fixture"
            )

    monkeypatch.setattr(activation.threading, "Thread", Worker)
    monkeypatch.setattr(activation.win32pipe, "CreateNamedPipe", lambda *args: pipe)
    monkeypatch.setattr(activation.win32pipe, "ConnectNamedPipe", connect)
    monkeypatch.setattr(activation.win32pipe, "DisconnectNamedPipe", disconnect)
    monkeypatch.setattr(
        activation.win32event, "CreateEvent", lambda *args: Handle("event")
    )
    monkeypatch.setattr(
        activation.win32event,
        "WaitForSingleObject",
        lambda *args: activation.win32event.WAIT_OBJECT_0,
    )
    monkeypatch.setattr(activation.win32event, "ResetEvent", lambda *args: None)
    monkeypatch.setattr(
        activation.pywintypes, "OVERLAPPED", lambda: type("Pending", (), {})()
    )
    monkeypatch.setattr(
        activation.win32file, "AllocateReadBuffer", lambda size: bytearray(size)
    )
    monkeypatch.setattr(activation.win32file, "ReadFile", read)
    monkeypatch.setattr(activation.win32file, "GetOverlappedResult", lambda *args: 8)
    monkeypatch.setattr(
        activation.win32file,
        "WriteFile",
        lambda *args: (
            winerror.ERROR_IO_PENDING if fault == "pending_write" else 0,
            None,
        ),
    )
    monkeypatch.setattr(
        activation.win32file, "CancelIo", lambda handle: cancelled.append(handle)
    )
    try:
        instance.listen(callback)
        assert closed == ["event", "pipe"]
        assert instance.failed.is_set() == (fault in {"connect", "read", "disconnect"})
        assert bool(delivered) == (
            fault not in {"connect", "cancel_connect", "read", "cancel_read"}
        )
        assert bool(cancelled) == (
            fault in {"cancel_connect", "cancel_read", "pending_write"}
        )
    finally:
        instance.close()


def test_lingering_listener_is_reported_after_mutex_release(workspace):
    instance = activation.SingleInstance(workspace)

    class Lingering:
        def join(self, **kwargs):
            pass

        def is_alive(self):
            return True

    instance.thread = Lingering()
    with pytest.raises(OperationError) as failure:
        instance.close()
    assert failure.value.issue == Issue.UNEXPECTED
    assert instance.stop.is_set()
