"""Read-only transfer preflight, wrapper trust and conservative collision checks."""

import hashlib
import json
import posixpath
from dataclasses import dataclass
from pathlib import Path

from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import remote_name
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.config_files import observe


@dataclass(frozen=True)
class PreparedTransfer:
    context: LaunchContext
    source: str
    destination: str
    backup: str


def overlap(first: str, second: str) -> bool:
    def canonical(value: str) -> str:
        result = posixpath.normpath(value.replace("\\", "/")).rstrip("/").casefold()
        return "" if result == "." else result

    a, b = canonical(first), canonical(second)
    if not a or not b:
        return True
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def local_path(value: str, protected: tuple[str, ...]) -> str:
    path = Path(value)
    try:
        for parent in (*reversed(path.parents), path):
            try:
                attributes = parent.lstat().st_file_attributes
            except FileNotFoundError:
                continue
            if attributes & 0x400:
                raise OperationError(Issue.TRANSFER_INPUT)
        resolved = str(path.resolve())
        if any(overlap(resolved, item) for item in protected):
            raise OperationError(Issue.TRANSFER_INPUT)
        if path.exists() and not path.is_dir():
            raise OperationError(Issue.TRANSFER_INPUT)
        return resolved
    except OSError as exc:
        raise OperationError(Issue.TRANSFER_INPUT) from exc


def prepare(remotes: RemoteService, profile: TransferProfile) -> PreparedTransfer:
    """Validate identity/trust before either dry-run or any mutating child launch."""
    binding, definitions, rows = remotes.snapshot()
    if profile.config_id != binding.config_id:
        raise OperationError(Issue.REMOTE_STALE)
    registry = remotes.registry(binding)
    providers = {p.name: p for p in registry}
    graph = RemoteGraph.build(definitions, registry)
    protected = (
        binding.path,
        str(remotes.repository.directory),
        str(remotes.service.private_directory),
    )

    def endpoint(endpoint: Endpoint) -> tuple[str, str, str, bool]:
        if not endpoint.remote_id:
            return endpoint.path, "local", local_path(endpoint.path, protected), False
        remote = next((r for r in rows if r.remote_id == endpoint.remote_id), None)
        if remote is None:
            raise OperationError(Issue.REMOTE_STALE)
        remotes.selected(remote, binding)
        name = remote_name(remote.name)
        lineage = graph.lineage(name)
        suffix = endpoint.path
        transformed = False
        for node in lineage:
            fields = definitions[node]
            secure_options(providers[fields["type"]], fields, connection=True)
            if fields["type"] in {"crypt", "chunker"}:
                transformed = True
                # The selected subpath no longer names a literal backend path.
                # Reserve the whole configured backing root for collision checks.
                suffix = ""
            if fields["type"] in {"crypt", "chunker", "alias"}:
                target = fields["remote"]
                if graph.edges[node] is None:
                    local = local_path(str(Path(target) / suffix), protected)
                    return name + ":" + endpoint.path, "local", local, transformed
                suffix = "/".join(
                    part
                    for part in (target.split(":", 1)[1].rstrip("/"), suffix)
                    if part
                )
        terminal = definitions[lineage[-1]]
        if terminal["type"] == "local":
            path = Path(suffix)
            if not path.is_absolute():
                path = Path(binding.cwd) / path
            return (
                name + ":" + endpoint.path,
                "local",
                local_path(str(path), protected),
                transformed,
            )
        # This fingerprint is memory-only; it never enters state, UI or logs.
        key = hashlib.sha256(json.dumps(terminal, sort_keys=True).encode()).hexdigest()
        return name + ":" + endpoint.path, key, suffix, transformed

    source, destination = endpoint(profile.source), endpoint(profile.destination)
    backup = endpoint(profile.backup) if profile.backup else None
    pairs = [(source, destination)]
    if backup:
        pairs.extend(((source, backup), (destination, backup)))
    for a, b in pairs:
        if a[1] == b[1] and overlap(a[2], b[2]):
            raise OperationError(Issue.TRANSFER_INPUT)
    if source[1] == "local" and not source[3] and not Path(source[2]).is_dir():
        raise OperationError(Issue.TRANSFER_INPUT)
    if observe(Path(binding.path)) != binding.observation:
        raise OperationError(Issue.CONFIG_CONFLICT)
    return PreparedTransfer(
        remotes.service.context(binding),
        source[0],
        destination[0],
        backup[0] if backup else "",
    )
