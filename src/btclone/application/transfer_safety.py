"""Read-only transfer preflight, wrapper trust and conservative collision checks."""

import threading
from dataclasses import dataclass, field, replace
from pathlib import Path

from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.application.transfer_configuration import refresh
from btclone.application.webdav_command import require_command_trust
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
    bisync_roots: tuple[str, ...] = ()
    allow_webdav_command: bool = False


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
    check_command_trust: bool
    local_roots: list[str] = field(default_factory=list[str])
    names: set[str] = field(default_factory=set[str])
    allow_webdav_command: bool = False

    def local(self, value: str) -> StoragePath:
        path = local_path(value, self.protected)
        self.local_roots.append(path)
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
            if self.check_command_trust:
                self.allow_webdav_command |= require_command_trust(
                    self.remotes, self.binding, self.rows, node, fields
                )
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
        return name + ":" + endpoint.path, remote_path(terminal, suffix), transformed


def prepare(
    remotes: RemoteService,
    profile: TransferProfile,
    cancel: threading.Event | None = None,
    *,
    check_command_trust: bool = True,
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
        remotes,
        binding,
        definitions,
        rows,
        graph,
        providers,
        protected,
        check_command_trust,
    )

    source, destination = (
        resolver.endpoint(profile.source),
        resolver.endpoint(profile.destination),
    )
    # A local alias may keep its remote UUID/name while being repointed. Bind
    # retained Bisync listings to the effective data trees, excluding backups.
    bisync_roots = (
        tuple(resolver.local_roots) if profile.kind == TransferKind.BISYNC else ()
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
    validate_trees(
        tuple(resolver.local_roots),
        cancel if cancel is not None else remotes.service.cancel,
    )
    return PreparedTransfer(
        remotes.service.context(binding),
        source[0],
        destination[0],
        backup[0] if backup else "",
        tuple(dict.fromkeys(resolver.local_roots)),
        LiveConfiguration.capture(binding, definitions, tuple(sorted(resolver.names))),
        source_backup[0] if source_backup else "",
        bisync_roots,
        resolver.allow_webdav_command,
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
