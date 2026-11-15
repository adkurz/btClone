"""Resolve transfer arguments and protect local btClone storage."""

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigBinding, LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import Provider, Remote, remote_name
from btclone.domain.transfer_paths import overlap
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.transfer_local import (
    local_root,
    require_local_options,
    validate_trees,
)


@dataclass(frozen=True)
class PreparedTransfer:
    context: LaunchContext
    source: str
    destination: str
    backup: str
    local_roots: tuple[str, ...] = ()
    source_backup: str = ""
    bisync_roots: tuple[str, ...] = field(default=(), repr=False)
    protected_config_dirs: tuple[Path, ...] = ()


def local_path(value: str, protected: tuple[str, ...]) -> str:
    path = local_root(value)
    try:
        for parent in (*reversed(path.parents), path):
            try:
                attributes = parent.lstat().st_file_attributes
            except FileNotFoundError:
                continue
            if attributes & 0x400:
                raise OperationError(Issue.TRANSFER_INPUT)
        resolved = str(local_root(str(path.resolve())))
        if any(overlap(resolved, item) for item in protected):
            raise OperationError(Issue.TRANSFER_INPUT)
        if path.exists() and not path.is_dir():
            raise OperationError(Issue.TRANSFER_INPUT)
        return resolved
    except OSError as exc:
        raise OperationError(Issue.TRANSFER_INPUT) from exc


@dataclass(repr=False)
class _EndpointResolver:
    """Per-preflight endpoint evidence, shared only across this profile's endpoints."""

    remotes: RemoteService
    binding: ConfigBinding
    definitions: dict[str, dict[str, str]]
    rows: tuple[Remote, ...]
    providers: tuple[Provider, ...]
    protected: tuple[str, ...]
    local_roots: list[str] = field(default_factory=list[str])
    data_roots: list[str] = field(default_factory=list[str])

    def local(self, value: str) -> None:
        path = local_path(value, self.protected)
        self.local_roots.append(path)
        self.data_roots.append(path)

    def endpoint(self, endpoint: Endpoint) -> str:
        if not endpoint.remote_id:
            self.local(endpoint.path)
            return endpoint.path
        remote = next((r for r in self.rows if r.remote_id == endpoint.remote_id), None)
        if remote is None:
            raise OperationError(Issue.REMOTE_STALE)
        self.remotes.selected(remote, self.binding)
        name = remote_name(remote.name)
        argument = name + ":" + endpoint.path
        try:
            graph = RemoteGraph.build(self.definitions, self.providers, root=name)
            lineage = graph.lineage(name)
        except OperationError as exc:
            if exc.issue != Issue.REMOTE_DEPENDENCY:
                raise
            # Rclone resolves provider-specific wrapper and inline expressions.
            return argument
        suffix = endpoint.path
        for node in lineage:
            fields = self.definitions[node]
            if fields["type"] in {"crypt", "chunker"}:
                # An encoded suffix need not correspond to a local path.
                suffix = ""
            if fields["type"] in {"crypt", "chunker", "alias"}:
                target = fields["remote"]
                if graph.edges[node] is None:
                    self.local(str(local_root(target, allow_drive_root=True) / suffix))
                    return argument
                suffix = "/".join(
                    part
                    for part in (target.split(":", 1)[1].rstrip("/"), suffix)
                    if part
                )
        terminal = self.definitions[lineage[-1]]
        if terminal["type"] == "local":
            require_local_options(terminal)
            path = Path(suffix)
            if not path.is_absolute():
                path = Path(self.binding.cwd) / path
            self.local(str(path))
        elif terminal["type"] == "webdav":
            # Keep access to work directories created by earlier versions.
            self.data_roots.append(
                json.dumps(
                    (
                        name,
                        terminal.get("url", ""),
                        suffix,
                        terminal.get("unix_socket", ""),
                    ),
                    ensure_ascii=False,
                )
            )
        return argument


def prepare(
    remotes: RemoteService,
    profile: TransferProfile,
    cancel: threading.Event | None = None,
) -> PreparedTransfer:
    """Resolve selected endpoints before a dry-run or transfer."""
    binding, definitions, rows = remotes.snapshot()
    if profile.config_id != binding.config_id:
        raise OperationError(Issue.REMOTE_STALE)
    endpoints = (
        profile.source,
        profile.destination,
        profile.backup,
        profile.source_backup,
    )
    providers = (
        remotes.registry(binding) if any(e and e.remote_id for e in endpoints) else ()
    )
    protected = (
        binding.path,
        # External bindings retain their approved link path. Local endpoints
        # resolve physically, so protect the verified target independently too.
        binding.observation.target,
        str(remotes.repository.directory),
        str(remotes.service.private_directory),
    )
    resolver = _EndpointResolver(
        remotes, binding, definitions, rows, providers, protected
    )

    source, destination = (
        resolver.endpoint(profile.source),
        resolver.endpoint(profile.destination),
    )
    # A remote may keep its UUID/name while pointing at a different data tree.
    # Capture the data roots before resolving backups, which have no baseline.
    bisync_roots = (
        tuple(resolver.data_roots) if profile.kind == TransferKind.BISYNC else ()
    )
    backup = resolver.endpoint(profile.backup) if profile.backup else None
    source_backup = (
        resolver.endpoint(profile.source_backup) if profile.source_backup else None
    )
    state = remotes.repository.directory
    protected_config_dirs = (
        remotes.service.private_directory,
        state / "config-backups",
        state / "config-transactions",
        state / "config-runtime",
        state / "config-work",
        state / "remote-tests",
    )
    local_roots = tuple(dict.fromkeys(resolver.local_roots))
    validate_trees(
        local_roots,
        cancel if cancel is not None else remotes.service.cancel,
        protected_config_dirs=protected_config_dirs,
    )
    return PreparedTransfer(
        remotes.service.context(binding),
        source,
        destination,
        backup or "",
        local_roots,
        source_backup or "",
        bisync_roots,
        protected_config_dirs,
    )
