"""Resolve transfer arguments and protect local btClone storage."""

import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigBinding, LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import SINGLE_TARGET
from btclone.domain.remotes import Remote, remote_name
from btclone.domain.transfer_paths import overlap
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.transfer_local import (
    local_root,
    require_local_options,
    validate_trees,
)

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
        self.wrapped_storage(name, endpoint.path)
        return name + ":" + endpoint.path

    def wrapped_storage(self, name: str, suffix: str) -> None:
        fields = self.definitions[name]
        seen: set[str] = set()
        while fields.get("type") in SINGLE_TARGET:
            target = fields.get("remote", "")
            if not target or target in seen:
                return  # rclone reports invalid or cyclic wrapper configurations.
            seen.add(target)
            if fields["type"] != "alias":
                # An encoded suffix need not correspond to a local path.
                suffix = ""
            remote, options, path = _wrapper_target(target)
            if not remote:
                # Validate the backing root before joining any child path.
                root = Path(path)
                if not root.anchor:
                    root = Path(self.binding.cwd) / root
                root = local_root(str(root), allow_drive_root=True)
                self.local(_join_wrapper_path(str(root), suffix))
                return
            if remote.startswith(":"):
                fields = {**options, "type": remote[1:]}
            else:
                # Named connection strings can override even the backend type.
                fields = {**self.definitions.get(remote, {}), **options}
            prefix = path if fields.get("type") == "local" else path.rstrip("/")
            suffix = _join_wrapper_path(prefix, suffix)
        if fields.get("type") == "local":
            require_local_options(fields)
            local = Path(suffix)
            if not local.drive:
                local = Path(self.binding.cwd) / local
            self.local(str(local))
        elif fields.get("type") == "webdav":
            # Keep access to work directories created by earlier versions.
            self.data_roots.append(
                json.dumps(
                    (
                        name,
                        fields.get("url", ""),
                        suffix,
                        fields.get("unix_socket", ""),
                    ),
                    ensure_ascii=False,
                )
            )


def prepare(
    remotes: RemoteService,
    profile: TransferProfile,
    cancel: threading.Event | None = None,
) -> PreparedTransfer:
    """Resolve selected endpoints before a dry-run or transfer."""
    binding, definitions, rows = remotes.snapshot()
    if profile.config_id != binding.config_id:
        raise OperationError(Issue.REMOTE_STALE)
    protected = (
        binding.path,
        # External bindings retain their approved link path. Local endpoints
        # resolve physically, so protect the verified target independently too.
        binding.observation.target,
        str(remotes.repository.directory),
        str(remotes.service.private_directory),
    )
    resolver = _EndpointResolver(remotes, binding, definitions, rows, protected)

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
