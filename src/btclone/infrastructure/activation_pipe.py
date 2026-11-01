"""Deadline-bound local activation transactions, with no blocking client reads."""

import threading
import time
from dataclasses import dataclass

import pywintypes
import win32con
import win32event
import win32file
import win32pipe
import winerror

from btclone.domain.models import Issue, OperationError


@dataclass
class _RetainedIO:
    """Keep native buffers alive if cancellation itself has not completed."""

    pipe: pywintypes.HANDLE
    event: pywintypes.HANDLE
    pending: pywintypes.OVERLAPPED
    buffer: bytearray
    message: bytes


_guard = threading.Lock()
_retained: _RetainedIO | None = None


def _release_previous() -> bool:
    global _retained
    if _retained is None:
        return True
    if win32event.WaitForSingleObject(_retained.event, 0) != win32event.WAIT_OBJECT_0:
        return False
    _retained.event.Close()
    _retained.pipe.Close()
    _retained = None
    return True


def exchange(
    name: str, message: bytes, stop: threading.Event, *, timeout: float = 3
) -> bytes | None:
    """Bound connection and the complete request/reply by one monotonic deadline.

    CallNamedPipe's timeout covers pipe availability only. Open an overlapped
    handle instead and cancel pending local I/O in this issuing thread before
    releasing its buffer/event. Cleanup has a separate one-second ceiling.
    The pipe name comes from the same-user/session/state-root instance binding.
    """
    deadline = time.monotonic() + timeout
    # Startup activation is serialized. Never accumulate abandoned native I/O:
    # at most one late cancellation retains its buffers, and subsequent calls
    # fail closed until that completion has actually been observed.
    if not _guard.acquire(blocking=False):
        return None
    try:
        if not _release_previous():
            return None
        return _exchange(name, message, stop, deadline)
    finally:
        _guard.release()


def _exchange(
    name: str, message: bytes, stop: threading.Event, deadline: float
) -> bytes | None:
    while not stop.is_set() and time.monotonic() < deadline:
        try:
            pipe = win32file.CreateFile(
                name,
                win32con.GENERIC_READ | win32con.GENERIC_WRITE,
                0,
                None,
                win32con.OPEN_EXISTING,
                win32con.FILE_FLAG_OVERLAPPED,
                None,
            )
        except pywintypes.error as exc:
            if exc.winerror not in (2, 231, 121):
                return None
            stop.wait(min(0.05, max(0, deadline - time.monotonic())))
            continue
        try:
            return _transaction(pipe, message, stop, deadline)
        except pywintypes.error:
            return None
        finally:
            if _retained is None or _retained.pipe is not pipe:
                pipe.Close()
    return None


def _transaction(
    pipe: pywintypes.HANDLE,
    message: bytes,
    stop: threading.Event,
    deadline: float,
) -> bytes | None:
    global _retained
    win32pipe.SetNamedPipeHandleState(pipe, win32pipe.PIPE_READMODE_MESSAGE, None, None)
    pending = pywintypes.OVERLAPPED()
    buffer = win32file.AllocateReadBuffer(16)
    event = win32event.CreateEvent(None, True, False, None)
    pending.hEvent = event
    outstanding = False
    try:
        if stop.is_set() or time.monotonic() >= deadline:
            return None
        status, _ = win32pipe.TransactNamedPipe(pipe, message, buffer, pending)
        outstanding = status == winerror.ERROR_IO_PENDING
        while outstanding:
            remaining = deadline - time.monotonic()
            if stop.is_set() or remaining <= 0:
                return None
            result = win32event.WaitForSingleObject(
                event, max(1, min(50, int(remaining * 1000)))
            )
            if result == win32event.WAIT_OBJECT_0:
                outstanding = False
            elif result != 258:  # WAIT_TIMEOUT.
                raise OperationError(Issue.ACTIVATION)
        size = win32file.GetOverlappedResult(pipe, pending, False)
        return bytes(buffer[:size])
    finally:
        try:
            if outstanding:
                # Cancellation is asynchronous. Retain ownership even if either
                # cancellation or the bounded completion wait itself fails.
                _retained = _RetainedIO(pipe, event, pending, buffer, message)
                win32file.CancelIo(pipe)
                if (
                    win32event.WaitForSingleObject(event, 1000)
                    != win32event.WAIT_OBJECT_0
                ):
                    raise OperationError(Issue.ACTIVATION)
                _retained = None
        finally:
            if _retained is None or _retained.event is not event:
                event.Close()
