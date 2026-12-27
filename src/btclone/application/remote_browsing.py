"""One worker-owned authenticated rclone controller per directory picker."""

import hmac
import json
import secrets
import time
from collections import OrderedDict
from contextlib import ExitStack
from sys import getsizeof
from threading import Event
from typing import Any, Never

from btclone.application.remote_testing import check_listing, directory_request
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_directory import Directory, checked_path, child
from btclone.domain.remotes import Remote
from btclone.infrastructure.config_rc import ConfigController

MAX_DIRECTORIES = 50
MAX_BYTES = 8 * 1024 * 1024
MAX_AGE = 60


class DirectoryCache:
    """Bound the lifetime, count and retained size of complete listings."""

    def __init__(self) -> None:
        self.entries: OrderedDict[str, tuple[float, int, Directory]] = OrderedDict()
        self.size = 0

    def get(self, path: str) -> Directory | None:
        entry = self.entries.get(path)
        if entry and time.monotonic() - entry[0] < MAX_AGE:
            self.entries.move_to_end(path)
            return entry[2]
        self.drop(path)
        return None

    def drop(self, path: str) -> None:
        if entry := self.entries.pop(path, None):
            self.size -= entry[1]

    def put(self, directory: Directory) -> None:
        path = directory.path
        self.drop(path)
        size = (
            getsizeof(path)
            + getsizeof(directory.names)
            + sum(map(getsizeof, directory.names))
        )
        if size > MAX_BYTES:
            return
        while len(self.entries) >= MAX_DIRECTORIES or self.size + size > MAX_BYTES:
            self.drop(next(iter(self.entries)))
        self.entries[path] = (time.monotonic(), size, directory)
        self.size += size


def directory_names(result: dict[str, Any], path: str) -> tuple[str, ...]:
    """Reject ambiguous, malformed or overly large results as a whole."""
    rows = result.get("list")
    if not isinstance(rows, list):
        raise OperationError(Issue.RC)
    if len(rows) > 50000:
        raise OperationError(Issue.OUTPUT_LIMIT)
    names: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("IsDir") is not True:
            raise OperationError(Issue.RC)
        name = row.get("Name")
        if not isinstance(name, str) or name != row.get("Path") or name in names:
            raise OperationError(Issue.RC)
        child(path, name)
        names.add(name)
    return tuple(sorted(names, key=lambda name: (name.casefold(), name)))


class DirectorySession:
    """Submit calls and close on the serialized worker. Only cancel is cross-thread."""

    def __init__(self, service: RemoteService, remote: Remote) -> None:
        self.service = service
        self.remote = remote
        self.cancel = Event()
        self.cache = DirectoryCache()
        self.stack = ExitStack()
        self.rc: ConfigController | None = None
        self._lineage: tuple[str, ...] = ()
        self._key = secrets.token_bytes(32)
        self._target = b""
        self._binding: ConfigBinding | None = None
        self._closed = False
        self._cleanup_failed = False

    def _disconnect(self) -> None:
        """Release the worker's controller without forgetting the original target."""
        self.rc = None
        self.cache = DirectoryCache()
        self.stack.close()

    def close(self) -> None:
        self._closed = True
        self._key = self._target = b""
        self._lineage = ()
        self._binding = None
        self._disconnect()
        if self._cleanup_failed:
            self._cleanup_failed = False
            raise OperationError(Issue.CLEANUP)

    def _check(self) -> None:
        if self._closed:
            raise OperationError(Issue.REMOTE_STALE)
        if self.cancel.is_set() or self.service.service.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    def _fingerprint(self, definitions: dict[str, dict[str, str]]) -> bytes:
        """Keep only a session-keyed comparison of the original dependency chain."""
        digest = hmac.new(self._key, digestmod="sha256")
        for name in self._lineage:
            fields = definitions.get(name, {})
            if fields.get("type") == "sftp":
                # The first SFTP listing can persist the detected shell.
                fields = {k: v for k, v in fields.items() if k != "shell_type"}
            digest.update(json.dumps((name, fields), sort_keys=True).encode())
        return digest.digest()

    def _invalidate(self) -> Never:
        self.close()
        raise OperationError(Issue.REMOTE_STALE)

    def _controller(self) -> ConfigController:
        self._check()
        if self.rc is None:
            binding, definitions, _ = self.service.snapshot()
            self._check()
            # A stopped read can leave the previous listing selectable. Never
            # establish a new baseline for that selection after reconnecting.
            if self._binding is not None:
                self._verify_binding(binding, self._binding)
                if self._fingerprint(definitions) != self._target:
                    self._invalidate()
            self.service.selected(self.remote, binding)
            self._lineage = check_listing(
                self.service, binding, definitions, self.remote
            )
            self._check()
            controller = self.service.controller(binding)
            controller.cancel = self.cancel
            with ExitStack() as opening:
                rc = opening.enter_context(controller.running())
                if rc.definitions() != definitions:
                    raise OperationError(Issue.REMOTE_STALE)
                self._target = self._fingerprint(definitions)
                self._binding = binding
                self.stack = opening.pop_all()
                self.rc = rc
        return self.rc

    def _verify_binding(self, binding: ConfigBinding, original: ConfigBinding) -> None:
        if (
            binding.config_id != original.config_id
            or binding.source != original.source
            or binding.path != original.path
            or binding.cwd != original.cwd
            or binding.location_context != original.location_context
            or binding.credential != original.credential
            or binding.observation.target != original.observation.target
            or binding.observation.protection != original.observation.protection
        ):
            self._invalidate()

    def _check_revision(self) -> None:
        """Check even cache hits without launching rclone for every navigation."""
        rc = self._controller()
        original = rc.context.binding
        active = self.service.repository.active()
        if (
            active is None
            or active.config_id != original.config_id
            or active.path != original.path
        ):
            self._invalidate()
        binding = self.service.service.observe_binding(active, check_default=False)
        self._verify_binding(binding, original)
        if binding != self._binding:
            self.verify_selection()
        self._check()

    def verify_selection(self) -> None:
        """Revalidate the original target before accepting a path or writing.

        A running rclone can reload config/dump while continuing to serve the
        old filesystem. Compare the independent live read to the opening chain.
        """
        rc = self._controller()
        binding, definitions, _ = self.service.snapshot()
        self._verify_binding(binding, rc.context.binding)
        self.service.selected(self.remote, binding)
        if (
            self._fingerprint(definitions) != self._target
            or self._fingerprint(rc.definitions()) != self._target
            or self.service.service.observe_binding(binding, check_default=False)
            != binding
        ):
            self._invalidate()
        self._binding = binding
        self._check()

    def read(self, path: str, *, refresh: bool = False) -> Directory:
        """Read a single level and never publish partial or cancelled results."""
        self._check()
        try:
            return self._read(path, refresh=refresh, interrupt_read=True)
        except OperationError as exc:
            if exc.issue == Issue.CLEANUP:
                self._closed = self._cleanup_failed = True
                raise
            if not self.cancel.is_set() or self._closed:
                raise
            # The interrupted socket can report EOF instead of cancellation.
            # Finish teardown on this worker before reporting a stopped read.
            try:
                self._disconnect()
            except Exception as failure:
                # Escape may already have queued close and skipped GUI delivery
                # of this read. Report the failure on that completion as well.
                self._closed = self._cleanup_failed = True
                raise OperationError(Issue.CLEANUP) from failure
            raise OperationError(Issue.CANCELLED) from exc

    def _read(
        self, path: str, *, refresh: bool, interrupt_read: bool = False
    ) -> Directory:
        path = checked_path(path, absolute=True)
        self._check_revision()
        if refresh:
            self.cache.drop(path)
        elif cached := self.cache.get(path):
            return cached
        rc = self._controller()
        request = directory_request(self.remote, path)
        names = directory_names(
            rc.call(
                "operations/list",
                request,
                output_limit=16 * 1024 * 1024,
                interrupt_read=interrupt_read,
            ),
            path,
        )
        self._check()
        try:
            features = rc.call(
                "operations/fsinfo",
                {"fs": request["fs"], "_config": request["_config"]},
                interrupt_read=interrupt_read,
            ).get("Features")
        except OperationError as error:
            if error.issue != Issue.REMOTE_UNSUPPORTED:
                raise
            features = None
        capability = (
            features.get("CanHaveEmptyDirectories")
            if isinstance(features, dict)
            else None
        )
        directory = Directory(
            path, names, capability if isinstance(capability, bool) else None
        )
        self._check_revision()
        self.cache.put(directory)
        return directory

    def create(self, path: str, name: str) -> Directory:
        """Recheck the live target, create one child and verify it by listing."""
        path = checked_path(path, absolute=True)
        new_path = child(path, name)
        current = self._read(path, refresh=True)
        if current.can_create is not True:
            raise OperationError(Issue.REMOTE_UNSUPPORTED)
        if name in current.names:
            raise FileExistsError
        self.cache.drop(path)
        self.cache.drop(new_path)
        request = directory_request(self.remote, path)
        self.verify_selection()
        rc = self._controller()
        rc.call(
            "operations/mkdir",
            {"fs": request["fs"], "remote": name, "_config": request["_config"]},
        )
        updated = self._read(path, refresh=True)
        if name not in updated.names:
            raise OperationError(Issue.REMOTE_CONNECTION)
        return updated
