"""Resolve transfer arguments and protect local btClone storage."""

import re
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from btclone.application.remotes import RemoteService
from btclone.application.transfer_upstreams import (
    AGGREGATE_BACKENDS,
    aggregate_targets,
    require_unambiguous_local_root,
)
from btclone.domain.configuration import ConfigBinding, LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RELATIONSHIPS, SINGLE_TARGET
from btclone.domain.remotes import Remote, remote_name
from btclone.domain.transfer_paths import StoragePath, TransferAccess, remote_path
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.transfer_local import local_root, protect_mount_caches

_WRAPPER_BACKENDS = SINGLE_TARGET | AGGREGATE_BACKENDS | {"hasher"}
_REMOTE_START = re.compile(r"^(:?[^,:/\\]+)([:,])")
_REMOTE_OPTION = re.compile(
    r""",([A-Za-z0-9_.]+)(?:=("(?:[^"]|"")*+"|'(?:[^']|'')*+'|[^'",:][^,:]*+|))?(?=[:,])"""
)


def _wrapper_target(value: str) -> tuple[str, dict[str, str], str]:
    """Read an rclone wrapper target with optional connection-string options."""
    prefix = _REMOTE_START.match(value) if ":" in value else None
    if prefix is None:
        return "", {}, value
    name, separator = prefix.groups()
    if separator == ":" and len(name) == 1 and name.isascii() and name.isalpha():
        return "", {}, value
    options: dict[str, str] = {}
    end = prefix.end() - 1
    # rclone allows flag options and quoted values with doubled quotes. A
    # colon inside a quoted value is data, including in nested targets.
    while value[end] == ",":
        option = _REMOTE_OPTION.match(value, end)
        if option is None:
            raise OperationError(Issue.TRANSFER_INPUT)
        key, setting = option.groups()
        if setting is None:
            setting = "true"
        elif setting.startswith(("'", '"')):
            quote = setting[0]
            setting = setting[1:-1].replace(quote * 2, quote)
        options[key] = setting
        end = option.end()
    return name, options, value[end + 1 :]


def _join_wrapper_path(root: str, child: str) -> str:
    # rclone joins child paths beneath the configured root, including when
    # a child has a leading slash. Path.__truediv__ can discard the root.
    if not root or not child:
        return root or child
    return root.rstrip("/\\") + "/" + child.lstrip("/\\")


@dataclass(frozen=True)
class PreparedTransfer:
    context: LaunchContext
    source: str
    destination: str
    backup: str
    local_roots: tuple[str, ...] = ()
    source_backup: str = ""
    # Collision evidence is transient and independent of the approved arguments.
    access: TransferAccess = field(
        default_factory=TransferAccess, compare=False, repr=False
    )


def local_path(value: str) -> str:
    path = local_root(value)
    try:
        if path.exists() and not path.is_dir():
            raise OperationError(Issue.TRANSFER_INPUT)
        return str(local_root(str(path.resolve())))
    except OSError as exc:
        raise OperationError(Issue.TRANSFER_INPUT) from exc


def _selected_remote(
    remotes: RemoteService,
    binding: ConfigBinding,
    rows: tuple[Remote, ...],
    remote_id: str,
) -> Remote:
    remote = next((row for row in rows if row.remote_id == remote_id), None)
    if remote is None:
        raise OperationError(Issue.REMOTE_STALE)
    remotes.selected(remote, binding)
    return remote


def validate_profile_remotes(remotes: RemoteService, profile: TransferProfile) -> None:
    """Check live configuration and remote identities for a name-only edit."""
    binding, _, rows = remotes.snapshot()
    if profile.config_id != binding.config_id:
        raise OperationError(Issue.REMOTE_STALE)
    for endpoint in (
        profile.source,
        profile.destination,
        profile.backup,
        profile.source_backup,
    ):
        if endpoint and endpoint.remote_id:
            _selected_remote(remotes, binding, rows, endpoint.remote_id)


@dataclass(frozen=True, repr=False)
class _StorageTarget:
    value: str
    suffix: str
    union_upstream: bool = False

    def parse(self) -> tuple[str, dict[str, str], str, bool]:
        """Strip Union tags only from the path after parsing connection options."""
        remote, options, path = _wrapper_target(self.value)
        if self.union_upstream:
            for tag in (":ro", ":nc", ":writeback"):
                if path.endswith(tag):
                    return remote, options, path.removesuffix(tag), tag == ":writeback"
        return remote, options, path, False


@dataclass(repr=False)
class _EndpointResolver:
    """Per-preflight endpoint evidence, shared only across this profile's endpoints."""

    remotes: RemoteService
    binding: ConfigBinding
    definitions: dict[str, dict[str, str]]
    rows: tuple[Remote, ...]
    cancel: threading.Event
    local_roots: list[str] = field(default_factory=list[str])

    reads: list[StoragePath] = field(default_factory=list[StoragePath])
    writes: list[StoragePath] = field(default_factory=list[StoragePath])
    uncertain: bool = False

    @property
    def root_count(self) -> int:
        return len(self.reads) + len(self.writes)

    def resolve(
        self, profile: TransferProfile
    ) -> tuple[str, str, str, str, TransferAccess]:
        source = self.endpoint(
            profile.source,
            write=profile.kind not in (TransferKind.COPY, TransferKind.SYNC),
        )
        destination = self.endpoint(profile.destination)
        backup = self.endpoint(profile.backup) if profile.backup else ""
        source_backup = (
            self.endpoint(profile.source_backup) if profile.source_backup else ""
        )
        access = TransferAccess(
            tuple(self.reads),
            tuple(self.writes),
            self.uncertain or self.root_count > 64,
        )
        return source, destination, backup, source_backup, access

    def local(self, value: str, *, write: bool) -> None:
        path = local_path(value)
        self.local_roots.extend((str(Path(value)), path))
        for root in {str(Path(value)), path}:
            self._reserve(StoragePath("local", "", root), write=write)

    def _reserve(self, root: StoragePath, *, write: bool) -> None:
        (self.writes if write else self.reads).append(root)

    def endpoint(self, endpoint: Endpoint, *, write: bool = True) -> str:
        if not endpoint.remote_id:
            self.local(endpoint.path, write=write)
            return endpoint.path
        remote = _selected_remote(
            self.remotes, self.binding, self.rows, endpoint.remote_id
        )
        name = remote_name(remote.name)
        self.wrapped_storage(name, endpoint.path, write=write)
        return name + ":" + endpoint.path

    def wrapped_storage(self, name: str, suffix: str, *, write: bool) -> None:
        """Walk branches iteratively and reuse evidence for identical targets."""
        type Wrapper = tuple[str, tuple[tuple[str, str], ...]]
        stack: list[tuple[Wrapper | None, Iterator[_StorageTarget], bool, int]] = [
            (None, iter((_StorageTarget(name + ":", suffix),)), write, self.root_count)
        ]
        active: set[Wrapper] = set()
        seen: set[_StorageTarget] = set()
        while stack:
            if self.cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            wrapper, targets, parent_write, start = stack[-1]
            target = next(targets, None)
            if target is None:
                stack.pop()
                if self.root_count == start:
                    self.uncertain = True
                if wrapper is not None:
                    active.remove(wrapper)
                continue
            if target in seen:
                self.uncertain = True
                continue
            seen.add(target)
            remote, options, path, writeback = target.parse()
            # Union may populate a writeback upstream on a read. Carry the
            # reservation through its wrappers without affecting sibling reads.
            branch_write = parent_write or writeback
            if not remote:
                # Validate the backing root before joining any child path.
                root = Path(path)
                if not root.anchor:
                    root = Path(self.binding.cwd) / root
                path = str(local_root(str(root), allow_drive_root=True))
                fields = {"type": "local"}
            elif remote.startswith(":"):
                fields = {**options, "type": remote[1:]}
            else:
                fields = {**self.definitions.get(remote, {}), **options}
            backend = fields.get("type", "")
            child = _join_wrapper_path(
                path if backend == "local" else path.rstrip("/"), target.suffix
            )
            if backend == "local":
                # Check the effective rclone root before resolving it as a
                # Windows path, including aliases and inline Local options.
                require_unambiguous_local_root(child, fields.get("encoding", ""))
                local = Path(child)
                if not local.drive:
                    local = Path(self.binding.cwd) / local
                self.local(str(local), write=branch_write)
                continue
            if backend not in _WRAPPER_BACKENDS:
                self._remote_root(fields, child, write=branch_write)
                continue
            key = (remote, tuple(sorted(options.items())))
            if key in active:
                self.uncertain = True
                continue  # rclone owns cyclic configuration errors.
            active.add(key)
            stack.append(
                (key, _children(backend, fields, child), branch_write, self.root_count)
            )

    def _remote_root(self, fields: dict[str, str], child: str, *, write: bool) -> None:
        if not fields.get("type") or RELATIONSHIPS.intersection(fields):
            self.uncertain = True
            return
        try:
            self._reserve(remote_path(fields, child), write=write)
        except OperationError:
            # Unknown aliasing prevents concurrency, not a serial rclone launch.
            self.uncertain = True


def _children(
    backend: str, fields: dict[str, str], suffix: str
) -> Iterator[_StorageTarget]:
    if backend in AGGREGATE_BACKENDS:
        for value, child in aggregate_targets(backend, fields, suffix):
            yield _StorageTarget(value, child, union_upstream=backend == "union")
    elif backend == "hasher":
        # Hasher joins the suffix to its upstream. An empty upstream is local.
        yield _StorageTarget(fields.get("remote", ""), suffix)
    elif upstream := fields.get("remote"):
        # An encoded suffix need not correspond to a local path.
        yield _StorageTarget(upstream, suffix if backend == "alias" else "")


def prepare(
    remotes: RemoteService,
    profile: TransferProfile,
    cancel: threading.Event | None = None,
    predecessors: tuple[TransferProfile, ...] = (),
) -> PreparedTransfer:
    """Resolve selected endpoints before a dry-run or transfer."""
    binding, definitions, rows = remotes.snapshot()
    if profile.config_id != binding.config_id:
        raise OperationError(Issue.REMOTE_STALE)
    cancel = cancel if cancel is not None else remotes.service.cancel
    resolver = _EndpointResolver(remotes, binding, definitions, rows, cancel)

    source, destination, backup, source_backup, access = resolver.resolve(profile)
    # A claim can race another alias edit. Resolve skipped jobs from the very
    # same configuration as the launch arguments, never from the earlier scan.
    for earlier in predecessors:
        if cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        other = _EndpointResolver(remotes, binding, definitions, rows, cancel)
        if earlier.profile_id == profile.profile_id or access.conflicts(
            other.resolve(earlier)[-1]
        ):
            raise OperationError(Issue.TRANSFER_BUSY)
    local_roots = tuple(dict.fromkeys(resolver.local_roots))
    protect_mount_caches(remotes.repository.directory, local_roots, cancel)
    return PreparedTransfer(
        remotes.service.context(binding),
        source,
        destination,
        backup or "",
        local_roots,
        source_backup or "",
        access,
    )
