"""Bounded, cancellable probe processes; no shell or inherited rclone overrides."""

import msvcrt
import os
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

import pywintypes
import win32pipe

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.process_tree import ProcessTree


def checked_command(arguments: list[str]) -> list[str]:
    """Check the exact Windows Popen serialization without exposing arguments."""
    # CreateProcessW includes the terminating NUL in its 32,767 UTF-16 units.
    command = subprocess.list2cmdline(arguments)
    if len(command.encode("utf-16-le", errors="surrogatepass")) // 2 + 1 > 32_767:
        raise OperationError(Issue.COMMAND_TOO_LONG)
    return arguments


def probe_environment() -> dict[str, str]:
    """Version probes need no config context. Never forward passwords or commands.

    Config discovery uses a separate policy preserving exact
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
    respond: Callable[[bytearray], bytes | None] | None = None,
    merge_stderr: bool = True,
) -> bytes:
    """Drain bounded stdout, optionally including stderr, from our child."""
    if not executable.is_absolute():
        raise OperationError(Issue.PATH)
    if cancel.is_set():
        raise OperationError(Issue.CANCELLED)
    try:
        process = subprocess.Popen(  # noqa: S603 -- validated absolute PE executable
            checked_command([str(executable), *arguments]),
            shell=False,
            stdin=subprocess.PIPE if respond else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if merge_stderr else subprocess.DEVNULL,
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
        buffer = _drain_probe(
            process, process.stdout, cancel, deadline, output_limit, respond
        )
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
        if respond is not None and process.stdin is not None:
            process.stdin.close()
        if process.stdout:
            process.stdout.close()


def _drain_probe(
    process: subprocess.Popen[bytes],
    stream: IO[bytes],
    cancel: threading.Event,
    deadline: float,
    output_limit: int,
    respond: Callable[[bytearray], bytes | None] | None = None,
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
            if respond is not None and process.stdin is not None:
                for _ in range(4):
                    line = respond(buffer)
                    if line is None:
                        break
                    if len(line) > 2048:
                        raise OperationError(Issue.REMOTE_INPUT)
                    process.stdin.write(line)
                    process.stdin.flush()
            continue
        if process.poll() is not None:
            break
        cancel.wait(0.02)
    return buffer
