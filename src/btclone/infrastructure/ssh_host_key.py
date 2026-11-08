"""Bounded public-key retrieval without an SSH login or configuration access."""

import sys
import threading
from pathlib import Path

from btclone.domain.models import Issue, OperationError
from btclone.domain.ssh_trust import fingerprint
from btclone.infrastructure.process import run_probe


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
        failure=Issue.REMOTE_CONNECTION,
    )
    try:
        public_key = output.decode("ascii")
    except UnicodeError as exc:
        raise OperationError(Issue.REMOTE_INPUT) from exc
    fingerprint(public_key)
    return public_key
