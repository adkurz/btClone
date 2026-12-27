"""One hidden foreground mount with authenticated RC and bounded diagnostics."""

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
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
import pywintypes
import win32pipe

from btclone.domain.configuration import LaunchContext
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode, MountProfile, WriteStatus
from btclone.domain.rclone_diagnostics import RcloneFailure, RcloneResponseError
from btclone.domain.vfs_diagnostics import count
from btclone.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from btclone.infrastructure.config_files import digest, write_private
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.mount_diagnostics import MountStartupDiagnostics
from btclone.infrastructure.mount_targets import MountVolume, ready
from btclone.infrastructure.mount_uploads import (
    MountUploads,
    active_upload_count,
    active_uploads,
)
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.process import checked_command
from btclone.infrastructure.process_tree import ProcessTree
from btclone.infrastructure.rclone_diagnostics import rc_error_message

# Go's HTTP client wraps cancellation with the request method and URL. WebDAV
# adds an outer message. Match the complete forms so provider text containing
# "context canceled" does not turn an unrelated failure into a cancellation.
_CANCELLED_HTTP_UPLOAD = re.compile(
    r'(?:unchunked simple update failed: )?(?:Put|Post|Patch) "https?://[^"\r\n]+": context canceled'
)


@dataclass(frozen=True)
class CoreStatsSample:
    """Worker-local response and the time window in which rclone measured it."""

    values: dict[str, Any] = field(default_factory=dict, repr=False)
    window: tuple[datetime, datetime] | None = None


def write_status(
    stats: dict[str, Any],
    core: dict[str, Any],
    cached: bool,
    *,
    cancelled: bool = False,
) -> WriteStatus:
    """Read independent aggregate counters, preserving partial evidence."""
    raw_disk = stats.get("diskCache")
    disk = cast(dict[str, Any], raw_disk) if isinstance(raw_disk, dict) else {}
    queued = count(disk.get("uploadsQueued")) if cached else 0
    uploading = (
        count(disk.get("uploadsInProgress")) if cached else active_upload_count(core)
    )
    cache_errors = count(disk.get("erroredFiles")) if cached else 0
    errors = count(core.get("errors"))
    transfers = core.get("transferring", [])
    direct_uploads = active_uploads(core)
    known_errors = max(cache_errors or 0, errors or 0)
    historical_errors_only = (
        bool(errors)
        and cache_errors == 0
        and core.get("fatalError") is False
        and (cancelled or (queued == uploading == 0 and direct_uploads is False))
    )
    return WriteStatus(
        queued,
        uploading,
        known_errors if known_errors or (cache_errors == errors == 0) else None,
        len(transfers) if core and isinstance(transfers, list) else None,
        historical_errors_only=historical_errors_only,
        core_upload_active=direct_uploads is True,
    )


def vfs_cache_errors(stats: dict[str, Any]) -> int | None:
    disk = stats.get("diskCache")
    return count(disk.get("erroredFiles")) if isinstance(disk, dict) else None


def _is_upload_cancellation(error: Any) -> bool:
    return isinstance(error, str) and (
        error == "context canceled"
        or _CANCELLED_HTTP_UPLOAD.fullmatch(error) is not None
    )


def _cancelled_uploads(history: dict[str, Any]) -> int:
    """Count only completed transfers explicitly marked cancelled by rclone."""
    entries = history.get("transferred")
    if not isinstance(entries, list):
        return 0
    cancellations = 0
    for entry in entries:
        if not isinstance(entry, dict):
            return 0
        transfer = cast(dict[str, Any], entry)
        error = transfer.get("error")
        if not isinstance(error, str) or type(transfer.get("checked")) is not bool:
            return 0
        if not transfer["checked"] and _is_upload_cancellation(error):
            cancellations += 1
    return cancellations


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
        self.volume = MountVolume.for_profile(profile)
        self.auth = runtime / f"mount-{uuid4()}.auth"
        self.auth_bytes = b""
        self.password = secrets.token_urlsafe(32)
        self.url = ""
        self.process: subprocess.Popen[bytes] | None = None
        self.tree: ProcessTree | None = None
        self._process_lock = threading.Lock()
        self._force_requested = threading.Event()
        self.client: httpx.Client | None = None
        self.buffer = bytearray()
        self.suppressed = 0
        self.backend = ""
        self.startup_diagnostics = MountStartupDiagnostics()
        self.startup_complete = False
        self.cache_start_failure: RcloneFailure | None = None
        self.cache_start_message = ""
        self.drain_stop = threading.Event()
        self.drain_lock = threading.Lock()
        self.drain_issue = Issue.NONE
        self.drainer: threading.Thread | None = None
        self.rc_verified = False
        self.live_configuration: LiveConfiguration | None = None
        self.uploads = MountUploads()
        self._cancelled_error_total = 0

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
                *self.volume.arguments(),
                "--rc",
                "--rc-addr",
                "127.0.0.1:0",
                "--rc-htpasswd",
                str(self.auth),
                "--log-level",
                "NOTICE",
                "--use-json-log",
            ]
            self._launch(arguments)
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

    def _launch(self, arguments: list[str]) -> None:
        environment = operation_environment(self.context.binding.location_context)
        # Publish the launched process and its Job together to the emergency
        # stop thread. No WinFsp, RC or cache work runs under this lock.
        with self._process_lock:
            if self.force_requested:
                raise OperationError(Issue.CANCELLED)
            process = self.process = subprocess.Popen(  # noqa: S603 -- validated executable and typed options
                checked_command(arguments),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                shell=False,
                cwd=self.context.binding.cwd,
                env=environment,
                creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,
            )
            try:
                self.tree = ProcessTree(process.pid)
            except Exception:
                process.kill()
                process.wait(timeout=3)
                raise

    @property
    def force_requested(self) -> bool:
        return self._force_requested.is_set()

    def request_force_stop(self) -> None:
        """Stop this launch from outside the status worker. Leave cleanup to it."""
        with self._process_lock:
            if self.process is not None and not self.alive():
                return
            self._force_requested.set()
            self._close_job()
            if self.process is not None and self.alive():
                self.process.kill()

    def _close_job(self) -> None:
        if self.tree:
            self.tree.close()
            self.tree = None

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
                self.startup_diagnostics.feed(chunk)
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

    def mark_ready(self) -> None:
        """End startup evidence collection after Windows verifies the filesystem."""
        with self.drain_lock:
            # WinFsp can report a ready filesystem after rclone disables a
            # failed VFS cache. Keep the classified cache error for readback.
            with suppress(OSError, OperationError):
                self.drain()
            self.startup_complete = True
            if self.startup_diagnostics.cache_error:
                self.cache_start_failure = self.startup_diagnostics.failure
                self.cache_start_message = self.startup_diagnostics.failure_message
            self.startup_diagnostics.clear()

    def snapshot_stop_errors(self) -> int:
        """Consume buffered log records before checking for errors during stop."""
        with self.drain_lock:
            try:
                self.drain()
            except OSError, OperationError:
                self.drain_issue = Issue.MOUNT_START
            return self.startup_diagnostics.error_generation

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def filesystem_ready(self) -> bool:
        return self.alive() and ready(self.target, self.volume)

    def read_core_stats(self) -> CoreStatsSample:
        """Bound the successful-transfer sample in time for upload accounting."""
        started = datetime.now(UTC)
        values = self.call("core/stats")
        return CoreStatsSample(values, (started, datetime.now(UTC)))

    def write_status(
        self, stats: dict[str, Any], *, core: CoreStatsSample | None = None
    ) -> tuple[WriteStatus, CoreStatsSample]:
        """Return the counters with the exact response used to calculate them."""
        if core is None:
            core = self.read_core_stats()
        vfs = self.profile.vfs
        cached = vfs.cache_mode not in {None, CacheMode.OFF}
        writes = write_status(stats, core.values, cached)
        buffered = (
            vfs.cache_mode in {CacheMode.WRITES, CacheMode.FULL}
            and vfs.write_back_s != 0
        )
        errors = count(core.values.get("errors"))
        if errors == 0:
            self._cancelled_error_total = 0
        if buffered and errors and writes.has_current_failure:
            core, cancelled = self._account_for_cancellations(core, errors)
            writes = write_status(stats, core.values, cached, cancelled=cancelled)
        return writes, core

    def _account_for_cancellations(
        self, core: CoreStatsSample, errors: int
    ) -> tuple[CoreStatsSample, bool]:
        last_error = core.values.get("lastError")
        if (
            not _is_upload_cancellation(last_error)
            or core.values.get("fatalError") is not False
        ):
            return core, False
        if errors == self._cancelled_error_total:
            return core, True
        try:
            history = self.call("core/transferred")
            # A new error between the two snapshots could make a later
            # cancellation look like evidence for an earlier real failure.
            current = self.read_core_stats()
        except OperationError:
            return core, False
        if (
            count(current.values.get("errors")) != errors
            or current.values.get("lastError") != last_error
            or current.values.get("fatalError") is not False
        ):
            return current, False
        # A single lastError is insufficient when several errors occurred.
        # Require a completed cancellation for each counted error. Remember
        # the corroborated total after rclone prunes its transfer history.
        if _cancelled_uploads(history) == errors:
            self._cancelled_error_total = errors
            return current, True
        return current, False

    def call(self, route: str, values: dict[str, Any] | None = None) -> dict[str, Any]:
        """Read the full config with the same byte budget as a fresh controller."""
        if (
            route
            not in {
                "core/version",
                "core/stats",
                "core/transferred",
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
        response_limit = CONFIG_SIZE_LIMIT if route == "config/dump" else 1024 * 1024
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
                        len(data) + len(chunk) > response_limit
                        or time.monotonic() > deadline
                    ):
                        raise OperationError(Issue.OUTPUT_LIMIT)
                    data.extend(chunk)
                if response.status_code != 200:
                    raise RcloneResponseError(Issue.RC, rc_error_message(data))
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
        with self._process_lock:
            if self.alive() and not force:
                raise OperationError(Issue.MOUNT_BUSY)
            self._close_job()
            if self.process and force and self.alive():
                self.process.kill()
        if self.process:
            self.process.wait(timeout=3)
            self.drain_stop.set()
            if self.drainer:
                self.drainer.join(timeout=1)
            with self.drain_lock:
                # Include the final error even if the child reached readiness.
                with suppress(OSError, OperationError):
                    self.drain()
                self.startup_diagnostics.finish()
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
