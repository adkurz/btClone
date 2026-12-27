"""Short-lived authenticated loopback controllers. Secret JSON stays in memory."""

import base64
import hashlib
import json
import msvcrt
import os
import re
import secrets
import subprocess
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
import pywintypes
import win32pipe

from btclone.domain.config_work import WorkKind
from btclone.domain.configuration import LaunchContext, RemoteMetadata
from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneResponseError
from btclone.domain.remotes import safe_backend
from btclone.infrastructure.config_diagnostics import (
    DIAGNOSTIC_LIMIT,
    check_config_save_log,
    directory_diagnostics,
    read_diagnostics,
)
from btclone.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from btclone.infrastructure.config_files import LIMIT, digest
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.config_work import tracked
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.process import checked_command
from btclone.infrastructure.process_tree import ProcessTree
from btclone.infrastructure.rclone_diagnostics import rc_error_message
from btclone.infrastructure.remote_setup_errors import setup_response_error

_CONFIG_WRITE_ROUTES = frozenset(
    {
        "config/create",
        "config/update",
        "config/password",
        "config/delete",
        "config/unset",
    }
)
_RC_TIMEOUT = httpx.Timeout(10, connect=2)
# SaveConfig reports failures after its own retries, which can outlast a normal
# RC request on Windows. Leave time for the diagnostic before closing the child.
_CONFIG_SAVE_TIMEOUT = httpx.Timeout(10, connect=2, read=20)
_DIRECTORY_ROUTES = {"operations/list", "operations/mkdir"}
_DIRECTORY_READS = {"operations/list", "operations/fsinfo"}


class ConfigController:
    """One owned process, random auth, OS-assigned port, no public/debug endpoint."""

    def __init__(
        self, context: LaunchContext, directory: Path, cancel: threading.Event
    ) -> None:
        self.context, self.directory, self.cancel = context, directory, cancel
        self.process: subprocess.Popen[bytes] | None = None
        self.tree: ProcessTree | None = None
        self.url = ""
        self.password = secrets.token_urlsafe(32)
        self._client: httpx.Client | None = None
        self._started = False

    @contextmanager
    def running(self) -> Generator[ConfigController]:
        """Own one client from readiness through the last request, then close it.

        Controllers are single-use: neither authentication nor pooled connections
        may survive a process lifetime or be shared with another launch context.
        """
        if self._started:
            raise OperationError(Issue.RC)
        self._started = True
        prepare_private_directory(self.directory)
        auth = self.directory / f"rc-{uuid4()}.auth"
        # Htpasswd SHA-1 is applied to a fresh random 256-bit token, never a
        # human password. This temporary artifact carries no config secrets.
        hashed = base64.b64encode(
            hashlib.sha1(self.password.encode(), usedforsecurity=False).digest()
        )
        auth_bytes = b"manager:{SHA}" + hashed + b"\n"
        with tracked(self.directory.parent, auth, WorkKind.AUTH, auth_bytes):
            yield from self._running(auth, auth_bytes)

    def _running(self, auth: Path, auth_bytes: bytes) -> Generator[ConfigController]:
        try:
            with verified_executable(self.context, self.cancel) as executable:
                self.process = subprocess.Popen(  # noqa: S603 -- held validated executable
                    checked_command(
                        [
                            str(executable),
                            "rcd",
                            *config_arguments(
                                Path(self.context.binding.path),
                                self.context.binding.credential,
                                directory=self.context.state_directory,
                            ),
                            "--rc-addr",
                            "127.0.0.1:0",
                            "--rc-htpasswd",
                            str(auth),
                            "--log-level",
                            "NOTICE",
                        ]
                    ),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    shell=False,
                    cwd=self.context.binding.cwd,
                    env=operation_environment(self.context.binding.location_context),
                    creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,
                )
                self.tree = ProcessTree(self.process.pid)
                with httpx.Client(
                    trust_env=False,
                    timeout=_RC_TIMEOUT,
                    auth=("manager", self.password),
                    follow_redirects=False,
                    limits=httpx.Limits(max_connections=1, max_keepalive_connections=1),
                ) as client:
                    self._client = client
                    self._ready()
                    yield self
        except (OSError, httpx.HTTPError) as exc:
            raise OperationError(Issue.RC) from exc
        finally:
            # The context manager closes the transport even when readiness or a
            # streamed request fails. Drop its reference before native cleanup,
            # which can itself fail while retaining owned recovery evidence.
            self._client = None
            self.url = ""
            self.password = ""
            if self.tree:
                self.tree.close()
            if self.process:
                if self.process.poll() is None:
                    self.process.kill()
                self.process.wait(timeout=3)
                if self.process.stderr:
                    self.process.stderr.close()
            # TerminateJobObject/job close is asynchronous. The process wait can
            # finish just before Windows releases the htpasswd file's last I/O
            # reference. Retry only native sharing violations, with exact bytes.
            self._dispose_auth(auth, auth_bytes)

    @staticmethod
    def _dispose_auth(auth: Path, auth_bytes: bytes) -> None:
        deadline = time.monotonic() + 1
        while True:
            try:
                dispose_leaf(auth, expected_sha256=digest(auth_bytes))
                break
            except OperationError as exc:
                cause = exc.__cause__
                if (
                    not isinstance(cause, pywintypes.error)
                    or cause.winerror not in {32, 33}
                    or time.monotonic() >= deadline
                ):
                    raise
                time.sleep(0.02)

    def _ready(self) -> None:
        process = self.process
        if process is None or process.stderr is None:
            raise OperationError(Issue.RC)
        handle = msvcrt.get_osfhandle(process.stderr.fileno())
        buffer = bytearray()
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if self.cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            if process.poll() is not None:
                raise OperationError(
                    Issue.CONFIG_LOCKED if self.context.binding.credential else Issue.RC
                )
            try:
                _, available, _ = win32pipe.PeekNamedPipe(handle, 0)
            except pywintypes.error as exc:
                raise OperationError(Issue.RC) from exc
            if available:
                buffer.extend(os.read(process.stderr.fileno(), min(4096, available)))
                if len(buffer) > 65536:
                    raise OperationError(Issue.OUTPUT_LIMIT)
                match = re.search(
                    rb"Serving remote control on http://127\.0\.0\.1:(\d+)/", buffer
                )
                if match:
                    self.url = "http://127.0.0.1:" + match[1].decode("ascii")
                    self.call("core/version", {})
                    return
            self.cancel.wait(0.02)
        raise OperationError(Issue.TIMEOUT)

    def call(
        self,
        route: str,
        values: dict[str, Any],
        *,
        output_limit: int = LIMIT,
        interrupt_read: bool = False,
    ) -> dict[str, Any]:
        """Only supported configuration routes; no arbitrary remote/job invocation."""
        if route not in {
            "core/version",
            "config/dump",
            "config/listremotes",
            "config/providers",
            "options/info",
            *_CONFIG_WRITE_ROUTES,
            *_DIRECTORY_ROUTES,
            "operations/fsinfo",
            "job/status",
            "config/oauthstatus",
            "core/obscure",
        }:
            raise OperationError(Issue.RC)
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if route == "options/info" and values != {"blocks": "main"}:
            raise OperationError(Issue.RC)
        client = self._client
        if client is None or not self.url:
            raise OperationError(Issue.RC)
        # A connection test can also save refreshed credentials or backend state.
        check_save = not values.get("_async") and (
            route in _CONFIG_WRITE_ROUTES or route in _DIRECTORY_ROUTES
        )
        try:
            payload = json.dumps(values, allow_nan=False).encode("utf-8")
            if len(payload) > LIMIT:
                raise OperationError(Issue.OUTPUT_LIMIT)
            if (
                route
                in {
                    "core/version",
                    "config/dump",
                    "config/listremotes",
                    "config/providers",
                }
                and values
            ):
                raise OperationError(Issue.RC)
            # Pool connections only; never replay response cookies as new state.
            client.cookies.clear()
            monitor = route in _DIRECTORY_ROUTES or route == "operations/fsinfo"
            interrupt = (
                self.cancel if interrupt_read and route in _DIRECTORY_READS else None
            )
            with (
                directory_diagnostics(self.process, interrupt=interrupt)
                if monitor and self.process is not None
                else nullcontext(),
                client.stream(
                    "POST",
                    self.url + "/" + route,
                    content=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=_CONFIG_SAVE_TIMEOUT if check_save else _RC_TIMEOUT,
                ) as response,
            ):
                buffer = bytearray()
                limit = min(LIMIT, output_limit)
                deadline = time.monotonic() + 15
                for chunk in response.iter_bytes():
                    if self.cancel.is_set():
                        raise OperationError(Issue.CANCELLED)
                    if time.monotonic() > deadline or len(buffer) + len(chunk) > limit:
                        raise OperationError(Issue.OUTPUT_LIMIT)
                    buffer.extend(chunk)
                self._check_response(route, response.status_code, buffer)
                if check_save and not monitor and self.process is not None:
                    drain_diagnostics(self, 0)
                result = json.loads(buffer)
                if not isinstance(result, dict):
                    raise OperationError(Issue.RC)
                return cast(dict[str, Any], result)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            issue = (
                Issue.TIMEOUT
                if route in _DIRECTORY_ROUTES
                and isinstance(exc, httpx.TimeoutException)
                else Issue.RC
            )
            raise OperationError(issue) from exc
        finally:
            client.cookies.clear()

    def _check_response(self, route: str, status: int, buffer: bytearray) -> None:
        """Keep provider/setup errors distinct without leaking raw responses."""
        if status != 200:
            if route in _DIRECTORY_ROUTES:
                from btclone.infrastructure.remote_connection import (
                    connection_error,
                )

                raise connection_error(buffer, status)
            if route == "config/providers":
                raise RcloneResponseError(
                    Issue.REMOTE_METADATA, rc_error_message(buffer)
                )
            if (
                route
                in {
                    "job/status",
                    "config/oauthstatus",
                    "core/obscure",
                    "operations/fsinfo",
                }
                and status == 404
            ):
                raise OperationError(Issue.REMOTE_UNSUPPORTED)
            if route in _CONFIG_WRITE_ROUTES or route == "core/obscure":
                raise setup_response_error(buffer, status)
            raise RcloneResponseError(
                Issue.CONFIG_LOCKED if self.context.binding.credential else Issue.RC,
                rc_error_message(buffer),
            )

    def definitions(self) -> dict[str, dict[str, str]]:
        try:
            return parse_definitions(self.call("config/dump", {}))
        except OperationError as exc:
            if exc.issue == Issue.RC and self._unlock_failed():
                raise OperationError(Issue.CONFIG_LOCKED) from exc
            raise

    def _unlock_failed(self) -> bool:
        """Recognize a rejected password when rclone exits during config/dump."""
        if self.context.binding.credential is None or self.process is None:
            return False
        try:
            diagnostic = read_diagnostics(self.process)
        except OSError, pywintypes.error:
            return False  # Preserve the original RC failure if stderr is unavailable.
        return (
            b"using --password-command derived password, unable to decrypt configuration"
            in diagnostic
            or b"Couldn't decrypt configuration, most likely wrong password"
            in diagnostic
        )


def drain_diagnostics(rc: ConfigController, total: int) -> int:
    """Check rclone's config-save diagnostic and discard the remaining raw log."""
    process = rc.process
    if process is None:
        raise OperationError(Issue.RC)
    try:
        data = read_diagnostics(process)
        check_config_save_log(data)
        total += len(data)
    except (OSError, pywintypes.error) as exc:
        raise OperationError(Issue.RC) from exc
    if total > DIAGNOSTIC_LIMIT:
        raise OperationError(Issue.OUTPUT_LIMIT)
    return total


def parse_definitions(raw: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Validate bounded secret-bearing rclone JSON before internal comparison."""
    if len(raw) > 4096:
        raise OperationError(Issue.CONFIG_INVALID)
    for name, fields in raw.items():
        if (
            not name
            or len(name) > 256
            or any(ord(c) < 32 for c in name)
            or not isinstance(fields, dict)
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        typed_fields = cast(dict[str, Any], fields)
        if len(typed_fields) > 4096 or any(
            not isinstance(value, str) for value in typed_fields.values()
        ):
            raise OperationError(Issue.CONFIG_INVALID)
    return raw


def metadata(definitions: dict[str, dict[str, str]]) -> tuple[RemoteMetadata, ...]:
    """Never pass option values, tokens, passwords or arbitrary dumps to the GUI."""
    return tuple(
        RemoteMetadata(name, safe_backend(fields.get("type", "")))
        for name, fields in definitions.items()
    )
