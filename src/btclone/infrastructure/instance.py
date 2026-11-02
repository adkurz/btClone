"""Same-user Windows mutex and ACL-protected, remote-rejecting activation pipe."""

import ctypes
import hashlib
import os
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32pipe
import win32security
import winerror

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.activation_pipe import exchange
from btclone.infrastructure.paths import private_descriptor, user_sid


class SingleInstance:
    """The mutex lives until disposal. Only a fixed activation message is accepted."""

    def __init__(self, directory: Path) -> None:
        identity = hashlib.sha256(str(directory).casefold().encode()).hexdigest()[:24]
        # Activation belongs to the user's current interactive Windows session;
        # an HWND in another login/RDP session cannot be made visible here.
        session = wintypes.DWORD()
        get_session = ctypes.WinDLL(
            "kernel32", use_last_error=True
        ).ProcessIdToSessionId
        get_session.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        get_session.restype = wintypes.BOOL
        if not get_session(os.getpid(), ctypes.byref(session)):
            raise OperationError(Issue.ACTIVATION)
        # Scope btClone activation to this user, session and exact state root.
        self.name = f"btClone-{user_sid()}-{session.value}-{identity}"
        attributes = win32security.SECURITY_ATTRIBUTES()
        attributes.SECURITY_DESCRIPTOR = private_descriptor()
        self.mutex = win32event.CreateMutex(attributes, False, "Local\\" + self.name)
        self.primary = win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS
        self.pipe_name = "\\\\.\\pipe\\" + self.name
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.failed = threading.Event()

    def activate(self) -> bool:
        """Request a restore without waiting indefinitely for the primary UI."""
        return exchange(self.pipe_name, b"ACTIVATE", self.stop) == b"OK"

    def listen(self, callback: Callable[[], None]) -> None:
        attributes = win32security.SECURITY_ATTRIBUTES()
        attributes.SECURITY_DESCRIPTOR = private_descriptor()
        # First-instance flag prevents attachment to a precreated pipe.
        pipe = win32pipe.CreateNamedPipe(
            self.pipe_name,
            win32pipe.PIPE_ACCESS_DUPLEX | win32con.FILE_FLAG_OVERLAPPED | 0x00080000,
            win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | 0x8,
            1,
            16,
            16,
            200,
            attributes,
        )

        def wait_io(overlapped: pywintypes.OVERLAPPED, deadline: float) -> bool:
            while not self.stop.is_set() and time.monotonic() < deadline:
                if (
                    win32event.WaitForSingleObject(overlapped.hEvent, 100)
                    == win32event.WAIT_OBJECT_0
                ):
                    return True
            # This same server thread issued the overlapped operation. CancelIo
            # cancels its own outstanding I/O; pywin32 does not expose CancelIoEx.
            win32file.CancelIo(pipe)
            win32event.WaitForSingleObject(overlapped.hEvent, 1000)
            return False

        def serve() -> None:
            try:
                while not self.stop.is_set():
                    event = win32event.CreateEvent(None, True, False, None)
                    pending = pywintypes.OVERLAPPED()
                    pending.hEvent = event
                    try:
                        connected = self._connect(pipe, pending, wait_io)
                        if not connected:
                            continue
                        win32event.ResetEvent(event)
                        buffer = win32file.AllocateReadBuffer(16)
                        status, _ = win32file.ReadFile(pipe, buffer, pending)
                        if status == winerror.ERROR_IO_PENDING and not wait_io(
                            pending, time.monotonic() + 1
                        ):
                            continue
                        size = win32file.GetOverlappedResult(pipe, pending, False)
                        if bytes(buffer[:size]) == b"ACTIVATE":
                            callback()
                            win32event.ResetEvent(event)
                            status, _ = win32file.WriteFile(pipe, b"OK", pending)
                            if status == winerror.ERROR_IO_PENDING:
                                wait_io(pending, time.monotonic() + 1)
                    except pywintypes.error as exc:
                        if exc.winerror not in (109, 232, 234, 995):
                            self.failed.set()
                            return
                    finally:
                        try:
                            win32pipe.DisconnectNamedPipe(pipe)
                        except pywintypes.error as exc:
                            if exc.winerror not in (233, 232):
                                self.failed.set()
                        event.Close()
            finally:
                pipe.Close()

        self.thread = threading.Thread(
            target=serve, name="window-activation", daemon=True
        )
        self.thread.start()

    @staticmethod
    def _connect(
        pipe: pywintypes.HANDLE,
        pending: pywintypes.OVERLAPPED,
        wait_io: Callable[[pywintypes.OVERLAPPED, float], bool],
    ) -> bool:
        """An early client may connect without signalling the overlapped event."""
        connected = False
        try:
            status = win32pipe.ConnectNamedPipe(pipe, pending)
            # pywin32 returns ERROR_PIPE_CONNECTED rather than
            # raising when a client won the connect race. That
            # path does not signal this OVERLAPPED event.
            connected = status in (0, winerror.ERROR_PIPE_CONNECTED)
            if not connected:
                connected = wait_io(pending, time.monotonic() + 3600)
        except pywintypes.error as exc:
            if exc.winerror == winerror.ERROR_PIPE_CONNECTED:
                connected = True
            else:
                raise
        return connected

    def close(self) -> None:
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
        self.mutex.Close()
        if self.thread and self.thread.is_alive():
            raise OperationError(Issue.UNEXPECTED)
