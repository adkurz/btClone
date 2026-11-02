"""Bounded, cancellable probe processes; no shell or inherited rclone overrides."""

import msvcrt
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import IO

import pywintypes
import win32pipe

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.process_tree import ProcessTree


def probe_environment() -> dict[str, str]:
    """Version probes need no config context. Never forward passwords or commands.

    Config discovery in Phase 3 will have a separate policy preserving exact
    RCLONE_CONFIG and approved location inputs; this policy must not be reused.
    """
    allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC"}
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


def run_probe(
    executable: Path,
    arguments: tuple[str, ...],
    cancel: threading.Event,
    *,
    timeout: float = 5.0,
    output_limit: int = 32768,
    environment: dict[str, str] | None = None,
    cwd: Path | None = None,
    failure: Issue = Issue.VERSION,
) -> bytes:
    """Drain stdout/stderr together with a fixed cap and kill only our child."""
    if not executable.is_absolute():
        raise OperationError(Issue.PATH)
    if cancel.is_set():
        raise OperationError(Issue.CANCELLED)
    try:
        process = subprocess.Popen(  # noqa: S603 -- validated absolute PE executable
            [str(executable), *arguments],
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=str(cwd or executable.parent),
            env=environment if environment is not None else probe_environment(),
            creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,  # CREATE_SUSPENDED.
        )
    except OSError as exc:
        raise OperationError(Issue.CHECK_FAILED) from exc
    tree: ProcessTree | None = None
    deadline = time.monotonic() + timeout
    try:
        tree = ProcessTree(process.pid)
        if process.stdout is None:
            raise OperationError(Issue.CHECK_FAILED)
        buffer = _drain_probe(process, process.stdout, cancel, deadline, output_limit)
        if process.returncode != 0:
            raise OperationError(failure)
        return bytes(buffer)
    except OSError as exc:
        raise OperationError(Issue.CHECK_FAILED) from exc
    finally:
        if tree:
            tree.close()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)
        if process.stdout:
            process.stdout.close()


def _drain_probe(
    process: subprocess.Popen[bytes],
    stream: IO[bytes],
    cancel: threading.Event,
    deadline: float,
    output_limit: int,
) -> bytearray:
    """Drain only available bytes; inherited pipe handles cannot extend the deadline."""
    buffer = bytearray()
    pipe_handle = msvcrt.get_osfhandle(stream.fileno())
    while True:
        if cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if time.monotonic() >= deadline:
            raise OperationError(Issue.TIMEOUT)
        try:
            _data, available, _remaining = win32pipe.PeekNamedPipe(pipe_handle, 0)
        except pywintypes.error as exc:
            if exc.winerror != 109:  # Broken pipe means EOF, not success.
                raise OperationError(Issue.CHECK_FAILED) from exc
            available = 0
        if available:
            # Only read bytes already present. No reader thread or blocking
            # close can outlive the deadline if descendants inherit stdout.
            chunk = os.read(stream.fileno(), min(available, 4096))
            if len(buffer) + len(chunk) > output_limit:
                raise OperationError(Issue.OUTPUT_LIMIT)
            buffer.extend(chunk)
            continue
        if process.poll() is not None:
            break
        cancel.wait(0.02)
    return buffer
