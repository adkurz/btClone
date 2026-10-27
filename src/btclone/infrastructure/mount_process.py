"""One hidden foreground mount, authenticated RC and bounded discarded diagnostics."""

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
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
import pywintypes
import win32pipe

from btclone.domain.configuration import LaunchContext
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile, WriteStatus
from btclone.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from btclone.infrastructure.config_files import digest, write_private
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.mount_targets import ready
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.process_tree import ProcessTree


def write_status(
    stats: dict[str, Any], queue: dict[str, Any], core: dict[str, Any], cached: bool
) -> WriteStatus:
    """Missing/malformed counters remain unknown, never an invented empty queue."""
    raw_disk = stats.get("diskCache", {})
    disk = cast(dict[str, Any], raw_disk) if isinstance(raw_disk, dict) else {}
    values: list[Any] = (
        [
            disk.get(key)
            for key in ("uploadsQueued", "uploadsInProgress", "erroredFiles")
        ]
        if cached
        else [None] * 3
    )
    if not cached:
        values = [0, 0, 0]
    transfers = core.get("transferring", [])
    if not isinstance(transfers, list) or len(cast(list[Any], transfers)) > 4096:
        return WriteStatus()
    items = queue.get("queue")
    if (
        not isinstance(items, list)
        or len(cast(list[Any], items)) > 4096
        or any(type(v) is not int or v < 0 for v in values)
    ):
        return WriteStatus()
    if len(cast(list[Any], items)) != values[0] + values[1]:
        return WriteStatus()
    if type(core.get("errors")) is not int or core["errors"] < 0:
        return WriteStatus()
    return WriteStatus(
        values[0],
        values[1],
        max(values[2], core["errors"]),
        len(cast(list[Any], transfers)),
        False if not cached else None,
    )


class MountProcess:
    """Worker-owned; raw backend diagnostics never leave this boundary.

    Closing a Job is reserved for observed exit or explicit force consent. A
    readiness/RC timeout retains the live process for user action and cache safety.
    """

    def __init__(
        self,
        context: LaunchContext,
        profile: MountProfile,
        target: str,
        cache: Path,
        runtime: Path,
    ) -> None:
        self.context, self.profile, self.target, self.cache = (
            context,
            profile,
            target,
            cache,
        )
        self.label = "btClone-" + profile.profile_id[:20]
        self.auth = runtime / f"mount-{uuid4()}.auth"
        self.auth_bytes = b""
        self.password = secrets.token_urlsafe(32)
        self.url = ""
        self.process: subprocess.Popen[bytes] | None = None
        self.tree: ProcessTree | None = None
        self.client: httpx.Client | None = None
        self.buffer = bytearray()
        self.suppressed = 0
        self.drain_stop = threading.Event()
        self.drain_lock = threading.Lock()
        self.drain_issue = Issue.NONE
        self.drainer: threading.Thread | None = None
        self.rc_verified = False
        self.live_configuration: LiveConfiguration | None = None

    def start(self, cancel: threading.Event) -> None:
        hashed = base64.b64encode(
            hashlib.sha1(self.password.encode(), usedforsecurity=False).digest()
        )
        self.auth_bytes = b"manager:{SHA}" + hashed + b"\n"
        write_private(self.auth, self.auth_bytes)
        with verified_executable(self.context, cancel) as executable:
            arguments = [str(executable), "mount", self.profile.name, self.target]
            # The caller supplies the validated current remote name, not profile text.
            arguments[2] = self.remote
            arguments += [
                *config_arguments(
                    Path(self.context.binding.path),
                    self.context.binding.credential,
                    directory=self.context.state_directory,
                ),
                *self.profile.vfs.arguments(),
                "--cache-dir",
                str(self.cache),
                "--volname",
                self.label,
                "--rc",
                "--rc-addr",
                "127.0.0.1:0",
                "--rc-htpasswd",
                str(self.auth),
                "--log-level",
                "NOTICE",
                "--contimeout",
                "5s",
                "--timeout",
                "15s",
                "--retries",
                "1",
                "--low-level-retries",
                "1",
                "--file-perms",
                "0600",
                "--dir-perms",
                "0700",
                "--vfs-handle-caching",
                "0s",
            ]
            if self.profile.mode.value == "network":
                arguments.append("--network-mode")
            self.process = subprocess.Popen(  # noqa: S603 -- validated executable and typed options
                arguments,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                shell=False,
                cwd=self.context.binding.cwd,
                env=operation_environment(self.context.binding.location_context),
                creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,
            )
            try:
                self.tree = ProcessTree(self.process.pid)
            except Exception:
                self.process.kill()
                self.process.wait(timeout=3)
                raise
        self.client = httpx.Client(
            trust_env=False,
            timeout=httpx.Timeout(3, connect=1),
            auth=("manager", self.password),
            follow_redirects=False,
            limits=httpx.Limits(max_connections=1, max_keepalive_connections=1),
        )
        self.drainer = threading.Thread(
            target=self._drain_background, name="mount-output", daemon=True
        )
        self.drainer.start()

    def _drain_background(self) -> None:
        while not self.drain_stop.is_set():
            try:
                with self.drain_lock:
                    self.drain()
            except OSError, OperationError:
                self.drain_issue = Issue.MOUNT_START
                return
            self.drain_stop.wait(0.02)

    remote: str = ""

    def drain(self) -> None:
        process = self.process
        if process is None or process.stderr is None or process.stderr.closed:
            return
        try:
            handle = msvcrt.get_osfhandle(process.stderr.fileno())
            for _ in range(16):
                _, available, _ = win32pipe.PeekNamedPipe(handle, 0)
                if not available:
                    break
                chunk = os.read(process.stderr.fileno(), min(4096, available))
                self.suppressed = min(self.suppressed + len(chunk), 2**63 - 1)
                if not self.url:
                    self.buffer.extend(chunk)
                    match = re.search(
                        rb"Serving remote control on http://127\.0\.0\.1:(\d+)/",
                        self.buffer,
                    )
                    if match and 1 <= int(match[1]) <= 65535:
                        self.url = "http://127.0.0.1:" + match[1].decode("ascii")
                        self.buffer.clear()
                    elif len(self.buffer) > 65536:
                        self.buffer = self.buffer[-1024:]
        except pywintypes.error as exc:
            if exc.winerror not in {109, 232} and self.alive():
                raise OperationError(Issue.MOUNT_START) from None

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def filesystem_ready(self) -> bool:
        return self.alive() and ready(self.target, self.label)

    def call(self, route: str, values: dict[str, Any] | None = None) -> dict[str, Any]:
        if (
            route
            not in {
                "core/version",
                "core/stats",
                "core/quit",
                "vfs/stats",
                "vfs/queue",
                "vfs/refresh",
                "vfs/forget",
                "rc/list",
                "operations/fsinfo",
                "vfs/poll-interval",
                "config/dump",
            }
            or not self.url
            or self.client is None
        ):
            raise OperationError(Issue.RC)
        try:
            self.rc_verified = False
            self.client.cookies.clear()
            with self.client.stream(
                "POST", self.url + "/" + route, json=values or {}
            ) as response:
                data = bytearray()
                deadline = time.monotonic() + 5
                for chunk in response.iter_bytes():
                    if (
                        len(data) + len(chunk) > 1024 * 1024
                        or time.monotonic() > deadline
                    ):
                        raise OperationError(Issue.OUTPUT_LIMIT)
                    data.extend(chunk)
                if response.status_code != 200:
                    raise OperationError(Issue.RC)
                result = json.loads(data)
                if not isinstance(result, dict):
                    raise OperationError(Issue.RC)
                self.rc_verified = True
                return cast(dict[str, Any], result)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            self.rc_verified = False
            raise OperationError(Issue.RC) from exc
        finally:
            self.client.cookies.clear()

    def dispose(self, *, force: bool = False) -> None:
        if self.alive() and not force:
            raise OperationError(Issue.MOUNT_BUSY)
        if self.tree:
            self.tree.close()
            self.tree = None
        if self.process:
            if force and self.alive():
                self.process.kill()
            self.process.wait(timeout=3)
            self.drain_stop.set()
            if self.drainer:
                self.drainer.join(timeout=1)
            if self.process.stderr:
                self.process.stderr.close()
        if self.client:
            self.client.close()
            self.client = None
        self.password = ""
        self.live_configuration = None
        self.url = ""
        self.rc_verified = False
        self.buffer.clear()
        if self.auth.exists():
            deadline = time.monotonic() + 1
            while True:
                try:
                    dispose_leaf(self.auth, expected_sha256=digest(self.auth_bytes))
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
