"""Bounded public-key retrieval without an SSH login or configuration access."""

import sys
import threading
from pathlib import Path

import win32api

from btclone.domain.models import Issue, OperationError
from btclone.domain.ssh_trust import fingerprint
from btclone.infrastructure.process import probe_environment, run_probe


def host_key_probe_environment() -> dict[str, str]:
    """Supply the Windows defaults AsyncSSH needs in the isolated process."""
    system_directory = win32api.GetSystemDirectory()
    return {
        **probe_environment(),
        # AsyncSSH resolves a username and home directory during option setup
        # even with user configuration and key loading disabled.
        "LOGNAME": "btclone",
        "USERPROFILE": system_directory,
        # ctypes.find_library requires PATH on Windows. Search only System32
        # for optional libraries, avoiding the user PATH and working directory.
        "PATH": system_directory,
    }


def retrieve(host: str, port: int, cancel: threading.Event) -> str:
    """Run our isolated handshake helper; no shell, user site or inherited secrets."""
    arguments = (
        ("--ssh-host-key",)
        if getattr(sys, "frozen", False)
        else ("-I", "-m", "btclone.ssh_host_key_helper")
    )
    output = run_probe(
        Path(sys.executable),
        (*arguments, host, str(port)),
        cancel,
        timeout=12,
        output_limit=16384,
        environment=host_key_probe_environment(),
        failure=Issue.REMOTE_CONNECTION,
        # Stdout is the key protocol. Dependency diagnostics must stay out of it.
        merge_stderr=False,
    )
    try:
        public_key = output.decode("ascii")
    except UnicodeError as exc:
        raise OperationError(Issue.REMOTE_INPUT) from exc
    fingerprint(public_key)
    return public_key
