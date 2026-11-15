"""Read-only transfer preflight, wrapper trust and conservative collision checks."""

import json
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path

from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.application.transfer_configuration import refresh
from btclone.domain.configuration import ConfigBinding, LaunchContext
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import Provider, Remote, remote_name
from btclone.domain.transfer_paths import StoragePath, overlap, remote_path
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.config_files import observe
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
    configuration: LiveConfiguration | None = field(
        default=None, compare=False, repr=False
    )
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
    graph: RemoteGraph
    providers: dict[str, Provider]
    protected: tuple[str, ...]
    local_roots: list[str] = field(default_factory=list[str])
    data_roots: list[str] = field(default_factory=list[str])
    names: set[str] = field(default_factory=set[str])

    def local(self, value: str) -> StoragePath:
        path = local_path(value, self.protected)
        self.local_roots.append(path)
        self.data_roots.append(path)
        return StoragePath("local", "", path)

    def endpoint(self, endpoint: Endpoint) -> tuple[str, StoragePath, bool]:
        if not endpoint.remote_id:
            return (
                endpoint.path,
                self.local(endpoint.path),
                False,
            )
        remote = next((r for r in self.rows if r.remote_id == endpoint.remote_id), None)
        if remote is None:
            raise OperationError(Issue.REMOTE_STALE)
        self.remotes.selected(remote, self.binding)
        name = remote_name(remote.name)
        lineage = self.graph.lineage(name)
        self.names.update(lineage)
        suffix = endpoint.path
        transformed = False
        for node in lineage:
            fields = self.definitions[node]
            secure_options(self.providers[fields["type"]], fields)
            if fields["type"] in {"crypt", "chunker"}:
                transformed = True
                # The selected subpath no longer names a literal backend path.
                # Reserve the whole configured backing root for collision checks.
                suffix = ""
            if fields["type"] in {"crypt", "chunker", "alias"}:
                target = fields["remote"]
                if self.graph.edges[node] is None:
                    return (
                        name + ":" + endpoint.path,
                        # Check before joining too: an absolute wrapper suffix
                        # can discard a drive/namespace in pathlib's join.
                        self.local(
                            str(local_root(target, allow_drive_root=True) / suffix)
                        ),
                        transformed,
                    )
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
            return (
                name + ":" + endpoint.path,
                self.local(str(path)),
                transformed,
            )
        storage = remote_path(terminal, suffix)
        if storage.backend == "webdav":
            # Collision checks intentionally ignore scheme and port. For Bisync
            # either can select a different tree, so use the full validated URL.
            self.data_roots.append(
                json.dumps(
                    (name, terminal["url"], suffix, terminal.get("unix_socket", "")),
                    ensure_ascii=False,
                )
            )
        return name + ":" + endpoint.path, storage, transformed


def prepare(
    remotes: RemoteService,
    profile: TransferProfile,
    cancel: threading.Event | None = None,
) -> PreparedTransfer:
    """Validate identity/trust before either dry-run or any mutating child launch."""
    binding, definitions, rows = remotes.snapshot()
    if profile.config_id != binding.config_id:
        raise OperationError(Issue.REMOTE_STALE)
    registry = remotes.registry(binding)
    providers = {p.name: p for p in registry}
    graph = RemoteGraph.build(definitions, registry)
    protected = (
        binding.path,
        # External bindings retain their approved link path. Local endpoints
        # resolve physically, so protect the verified target independently too.
        binding.observation.target,
        str(remotes.repository.directory),
        str(remotes.service.private_directory),
    )
    resolver = _EndpointResolver(
        remotes, binding, definitions, rows, graph, providers, protected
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
    pairs = [(source, destination)]
    if backup:
        pairs.extend(((source, backup), (destination, backup)))
    if source_backup:
        pairs.extend(((source, source_backup), (destination, source_backup)))
        if backup:
            pairs.append((backup, source_backup))
    for a, b in pairs:
        if a[1].conflicts(b[1]):
            raise OperationError(Issue.TRANSFER_INPUT)
    if (
        source[1].backend == "local"
        and not source[2]
        and not Path(source[1].path).is_dir()
    ):
        raise OperationError(Issue.TRANSFER_INPUT)
    if observe(Path(binding.path)) != binding.observation:
        raise OperationError(Issue.CONFIG_CONFLICT)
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
        source[0],
        destination[0],
        backup[0] if backup else "",
        local_roots,
        LiveConfiguration.capture(binding, definitions, tuple(sorted(resolver.names))),
        source_backup[0] if source_backup else "",
        bisync_roots,
        protected_config_dirs,
    )


def revalidate(
    remotes: RemoteService,
    profile: TransferProfile,
    previous: PreparedTransfer,
    cancel: threading.Event | None = None,
) -> PreparedTransfer:
    """Renew read-only evidence without changing the reviewed transfer semantics."""
    if previous.configuration is None:
        raise OperationError(Issue.TRANSFER_REVIEW)
    refresh(remotes.service, previous.context, previous.configuration)
    current = prepare(remotes, profile, cancel)
    if (
        replace(current, context=previous.context) != previous
        or replace(previous.context, binding=current.context.binding) != current.context
    ):
        raise OperationError(Issue.TRANSFER_REVIEW)
    return current
