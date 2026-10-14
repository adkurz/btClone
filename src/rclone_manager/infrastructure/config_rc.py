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
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
import pywintypes
import win32pipe

from rclone_manager.domain.configuration import LaunchContext, RemoteMetadata
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from rclone_manager.infrastructure.config_files import LIMIT, digest, write_private
from rclone_manager.infrastructure.config_runtime import verified_executable
from rclone_manager.infrastructure.owned_files import dispose_leaf
from rclone_manager.infrastructure.paths import prepare_directory
from rclone_manager.infrastructure.process_tree import ProcessTree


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

    @contextmanager
    def running(self) -> Generator[ConfigController]:
        prepare_directory(self.directory)
        auth = self.directory / f"rc-{uuid4()}.auth"
        # Htpasswd SHA-1 is applied to a fresh random 256-bit token, never a
        # human password. This temporary artifact carries no config secrets.
        hashed = base64.b64encode(
            hashlib.sha1(self.password.encode(), usedforsecurity=False).digest()
        )
        auth_bytes = b"manager:{SHA}" + hashed + b"\n"
        write_private(auth, auth_bytes)
        try:
            with verified_executable(self.context, self.cancel) as executable:
                self.process = subprocess.Popen(  # noqa: S603 -- held validated executable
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
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    shell=False,
                    cwd=self.context.binding.cwd,
                    env=operation_environment(self.context.binding.location_context),
                    creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,
                )
                self.tree = ProcessTree(self.process.pid)
                self._ready()
                yield self
        except OSError as exc:
            raise OperationError(Issue.RC) from exc
        finally:
            if self.tree:
                self.tree.close()
            if self.process:
                if self.process.poll() is None:
                    self.process.kill()
                self.process.wait(timeout=3)
                if self.process.stderr:
                    self.process.stderr.close()
            self.password = ""
            # TerminateJobObject/job close is asynchronous. The process wait can
            # finish just before Windows releases the htpasswd file's last I/O
            # reference. Retry only native sharing violations, with exact bytes.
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

    def call(self, route: str, values: dict[str, Any]) -> dict[str, Any]:
        """Only supported configuration routes; no arbitrary remote/job invocation."""
        if route not in {
            "core/version",
            "config/dump",
            "config/listremotes",
            "config/providers",
            "config/create",
            "config/update",
            "config/password",
            "config/delete",
            "config/unset",
            "operations/list",
            "job/status",
            "config/oauthstatus",
            "core/obscure",
        }:
            raise OperationError(Issue.RC)
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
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
            with (
                httpx.Client(
                    trust_env=False,
                    timeout=httpx.Timeout(10, connect=2),
                    auth=("manager", self.password),
                ) as client,
                client.stream(
                    "POST",
                    self.url + "/" + route,
                    content=payload,
                    headers={"Content-Type": "application/json"},
                ) as response,
            ):
                buffer = bytearray()
                deadline = time.monotonic() + 15
                for chunk in response.iter_bytes():
                    if self.cancel.is_set():
                        raise OperationError(Issue.CANCELLED)
                    if time.monotonic() > deadline or len(buffer) + len(chunk) > LIMIT:
                        raise OperationError(Issue.OUTPUT_LIMIT)
                    buffer.extend(chunk)
                if response.status_code != 200:
                    if route == "operations/list":
                        from rclone_manager.infrastructure.remote_connection import (
                            connection_error,
                        )

                        raise connection_error(bytes(buffer))
                    if route == "config/providers":
                        raise OperationError(Issue.REMOTE_METADATA)
                    if (
                        route in {"job/status", "config/oauthstatus", "core/obscure"}
                        and response.status_code == 404
                    ):
                        raise OperationError(Issue.REMOTE_UNSUPPORTED)
                    if route in {
                        "config/create",
                        "config/update",
                        "config/password",
                        "config/delete",
                        "config/unset",
                        "core/obscure",
                    }:
                        raise OperationError(Issue.REMOTE_SETUP)
                    raise OperationError(
                        Issue.CONFIG_LOCKED
                        if self.context.binding.credential
                        else Issue.RC
                    )
                result = json.loads(buffer)
                if not isinstance(result, dict):
                    raise OperationError(Issue.RC)
                return cast(dict[str, Any], result)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise OperationError(Issue.RC) from exc

    def definitions(self) -> dict[str, dict[str, str]]:
        raw = self.call("config/dump", {})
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
        RemoteMetadata(
            name,
            backend
            if re.fullmatch(r"[a-z][a-z0-9_]{0,63}", backend := fields.get("type", ""))
            else "",
        )
        for name, fields in definitions.items()
    )
