"""One worker-owned authenticated rclone controller per directory picker."""

import time
from collections import OrderedDict
from contextlib import ExitStack
from sys import getsizeof
from threading import Event
from typing import Any

from btclone.application.remote_testing import check_listing, directory_request
from btclone.application.remotes import RemoteService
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

    def close(self) -> None:
        self.rc = None
        self.cache = DirectoryCache()
        self.stack.close()

    def _check(self) -> None:
        if self.cancel.is_set() or self.service.service.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    def _controller(self) -> ConfigController:
        self._check()
        if self.rc is None:
            binding, definitions, _ = self.service.snapshot()
            self.service.selected(self.remote, binding)
            check_listing(self.service, binding, definitions, self.remote)
            self._check()
            controller = self.service.controller(binding)
            controller.cancel = self.cancel
            with ExitStack() as opening:
                rc = opening.enter_context(controller.running())
                if rc.definitions() != definitions:
                    raise OperationError(Issue.REMOTE_STALE)
                self.stack = opening.pop_all()
                self.rc = rc
        return self.rc

    def read(self, path: str, *, refresh: bool = False) -> Directory:
        """Read a single level and never publish partial or cancelled results."""
        self._check()
        path = checked_path(path, absolute=True)
        if refresh:
            self.cache.drop(path)
        elif cached := self.cache.get(path):
            return cached
        rc = self._controller()
        request = directory_request(self.remote, path)
        names = directory_names(
            rc.call("operations/list", request, output_limit=16 * 1024 * 1024), path
        )
        self._check()
        try:
            features = rc.call(
                "operations/fsinfo",
                {"fs": request["fs"], "_config": request["_config"]},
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
        self._check()
        self.cache.put(directory)
        return directory

    def create(self, path: str, name: str) -> Directory:
        """Recheck the live target, create one child and verify it by listing."""
        path = checked_path(path, absolute=True)
        new_path = child(path, name)
        rc = self._controller()
        binding, definitions, _ = self.service.snapshot()
        self.service.selected(self.remote, binding)
        if binding.path != rc.context.binding.path or definitions != rc.definitions():
            raise OperationError(Issue.REMOTE_STALE)
        current = self.read(path, refresh=True)
        if current.can_create is not True:
            raise OperationError(Issue.REMOTE_UNSUPPORTED)
        if name in current.names:
            raise FileExistsError
        self.cache.drop(path)
        self.cache.drop(new_path)
        request = directory_request(self.remote, path)
        self._check()
        rc.call(
            "operations/mkdir",
            {"fs": request["fs"], "remote": name, "_config": request["_config"]},
        )
        updated = self.read(path, refresh=True)
        if name not in updated.names:
            raise OperationError(Issue.REMOTE_CONNECTION)
        return updated
