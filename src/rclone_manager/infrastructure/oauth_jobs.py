"""Owned asynchronous RC authorization with a bounded lifetime and safe URL.

Rclone owns OAuth state verification and token exchange. Only its private
loopback start URL crosses to the GUI; job output and provider errors never do.
"""

import msvcrt
import os
import threading
import time
from collections.abc import Callable
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit

import pywintypes
import win32pipe

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_rc import ConfigController


def browser_url(value: object) -> str:
    if (
        not isinstance(value, str)
        or len(value) > 4096
        or any(ord(c) < 32 for c in value)
    ):
        raise OperationError(Issue.RC)
    try:
        parts = urlsplit(value)
        query = parse_qs(parts.query, strict_parsing=True)
        valid = (
            parts.scheme == "http"
            and parts.hostname == "127.0.0.1"
            and parts.port == 53682
            and parts.path == "/auth"
            and not parts.username
            and not parts.password
            and not parts.fragment
            and set(query) == {"state"}
            and len(query["state"]) == 1
            and 16 <= len(query["state"][0]) <= 512
        )
    except ValueError as exc:
        raise OperationError(Issue.RC) from exc
    if not valid:
        raise OperationError(Issue.RC)
    return value


def drain(rc: ConfigController, total: int) -> int:
    """Discard child diagnostics, bounded even when a provider echoes secrets."""
    if rc.process is None or rc.process.stderr is None:
        raise OperationError(Issue.RC)
    try:
        handle = msvcrt.get_osfhandle(rc.process.stderr.fileno())
        _, available, _ = win32pipe.PeekNamedPipe(handle, 0)
        if available:
            total += len(os.read(rc.process.stderr.fileno(), min(available, 65536)))
    except (OSError, pywintypes.error) as exc:
        raise OperationError(Issue.RC) from exc
    if total > 1024 * 1024:
        raise OperationError(Issue.OUTPUT_LIMIT)
    return total


def authorization_job(
    rc: ConfigController,
    values: dict[str, Any],
    cancel: threading.Event,
    deadline: float,
    publish: Callable[[str], None],
) -> dict[str, Any]:
    """Keep the same controller alive until completion; kill its Job on exit.

    No automatic browser launch from a child process: the GUI explicitly opens
    the validated loopback URL. Rclone's config_ inputs are ephemeral: the
    no-browser setting stays in its config mapper, never in the live file.
    """
    request = {
        **values,
        "parameters": {
            **values.get("parameters", {}),
            "config_auth_no_browser": "true",
        },
        "_async": True,
    }
    job = rc.call("config/update", request)
    identity = job.get("jobid")
    execute = job.get("executeId")
    if (
        type(identity) is not int
        or identity < 1
        or not isinstance(execute, str)
        or not execute
    ):
        raise OperationError(Issue.RC)
    published = False
    total = 0
    while True:
        if cancel.is_set() or rc.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if time.monotonic() >= deadline:
            raise OperationError(Issue.TIMEOUT)
        total = drain(rc, total)
        status = rc.call("job/status", {"jobid": identity})
        if (
            type(status.get("finished")) is not bool
            or type(status.get("id")) is not int
            or status.get("id") != identity
            or status.get("executeId") != execute
        ):
            raise OperationError(Issue.RC)
        if status["finished"]:
            if status.get("success") is not True or status.get("error"):
                raise OperationError(Issue.REMOTE_SETUP)
            output = status.get("output")
            if not isinstance(output, dict):
                raise OperationError(Issue.RC)
            return cast(dict[str, Any], output)
        if not published:
            auth = rc.call("config/oauthstatus", {})
            if auth.get("status") == "running":
                publish(browser_url(auth.get("authUrl")))
                published = True
            elif auth.get("status") != "stopped":
                raise OperationError(Issue.RC)
        cancel.wait(0.1)
