"""Drain rclone's private diagnostic pipe while a directory request is in flight."""

import msvcrt
import os
import subprocess
import threading
from collections.abc import Generator
from contextlib import contextmanager

import pywintypes
import win32pipe

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import RemoteSetupError, SetupFailureReason

DIAGNOSTIC_LIMIT = 1024 * 1024


def check_config_save_log(data: bytes) -> None:
    """Rclone's save helper reports exhausted retries on stderr, including over RC."""
    for line in data.splitlines():
        _, marker, text = line.partition(b"ERROR : Failed to save config after ")
        if marker:
            raise RemoteSetupError(
                SetupFailureReason.CONFIG_SAVE,
                Issue.CONFIG_ACCESS,
                rclone_message=(marker.removeprefix(b"ERROR : ") + text).decode(
                    "utf-8", errors="replace"
                ),
            )


def read_diagnostics(process: subprocess.Popen[bytes]) -> bytes:
    """Read only bytes already available to the sole owner of this pipe."""
    if process.stderr is None:
        raise OSError("Missing rclone diagnostics pipe")
    fd = process.stderr.fileno()
    _, available, _ = win32pipe.PeekNamedPipe(msvcrt.get_osfhandle(fd), 0)
    return os.read(fd, min(available, 65536)) if available else b""


@contextmanager
def directory_diagnostics(
    process: subprocess.Popen[bytes], *, interrupt: threading.Event | None = None
) -> Generator[None]:
    """Drain before rclone can block writing stderr ahead of its HTTP response.

    The controller serializes requests. Hand the pipe back before the next
    request, even on cancellation, an HTTP error or a response size failure.
    Only picker reads opt into interruption. Ending their private child wakes
    a blocked HTTP read. The worker still owns the job, wait and auth cleanup.
    """
    stop = threading.Event()
    data = bytearray()
    issue = Issue.NONE

    def consume() -> None:
        nonlocal issue
        try:
            while True:
                # Take one final snapshot after the response, even if the
                # request finished before this thread was first scheduled.
                finished = stop.is_set()
                if not finished and interrupt is not None and interrupt.is_set():
                    process.kill()
                    return
                chunk = read_diagnostics(process)
                if len(data) + len(chunk) > DIAGNOSTIC_LIMIT:
                    issue = Issue.OUTPUT_LIMIT
                elif issue == Issue.NONE:
                    data.extend(chunk)
                if finished:
                    return
                if not chunk:
                    stop.wait(0.02)
        except OSError, pywintypes.error:
            issue = Issue.RC

    reader = threading.Thread(target=consume, name="directory-stderr", daemon=True)
    reader.start()
    try:
        yield
    finally:
        stop.set()
        reader.join(timeout=2)
    # Preserve the primary request error. Only a successful response needs
    # the additional check for failed token or backend configuration saves.
    if reader.is_alive():
        raise OperationError(Issue.TIMEOUT)
    if issue != Issue.NONE:
        raise OperationError(issue)
    check_config_save_log(bytes(data))
