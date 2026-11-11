"""Read current supported VFS APIs without disclosing config dumps or RC secrets."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from btclone.domain.models import Issue, OperationError
from btclone.domain.vfs_diagnostics import VfsDiagnostics, count, queue_entries
from btclone.infrastructure.config_files import observe

if TYPE_CHECKING:
    from btclone.application.mounts import MountService


def diagnostics(service: MountService, identity: str) -> VfsDiagnostics:
    process = service.processes.get(identity)
    if process is None or not process.alive():
        raise OperationError(Issue.MOUNT_BUSY)
    result = VfsDiagnostics(datetime.now(UTC).isoformat())
    try:
        commands = process.call("rc/list").get("commands")
        if (
            not isinstance(commands, list)
            or len(commands) > 2048
            or any(
                not isinstance(c, dict)
                or not isinstance(cast(dict[str, Any], c).get("Path"), str)
                for c in commands
            )
        ):
            raise OperationError(Issue.RC)
        routes = frozenset(
            cast(str, c["Path"]) for c in cast(list[dict[str, Any]], commands)
        )
        result = replace(result, routes=routes)
        if "vfs/queue" in routes:
            result = replace(result, queue=queue_entries(process.call("vfs/queue")))
        if "vfs/stats" in routes:
            stats = process.call("vfs/stats").get("diskCache")
            if stats is not None:
                if not isinstance(stats, dict):
                    raise OperationError(Issue.RC)
                stats = cast(dict[str, Any], stats)
                result = replace(
                    result,
                    bytes_used=count(stats.get("bytesUsed")),
                    files=count(stats.get("files")),
                    out_of_space=stats.get("outOfSpace")
                    if type(stats.get("outOfSpace")) is bool
                    else None,
                )
        if "operations/fsinfo" in routes:
            if process.allow_webdav_command and (
                process.live_configuration is None
                or observe(Path(process.context.binding.path))
                != process.live_configuration.binding.observation
            ):
                # This RC route can open a backend anew after a config reload.
                raise OperationError(Issue.CONFIG_CONFLICT)
            raw: Any = process.call("operations/fsinfo", {"fs": process.remote}).get(
                "Features"
            )
            if not isinstance(raw, dict):
                raise OperationError(Issue.RC)
            raw = cast(dict[str, Any], raw)
            # Show only named capabilities, never arbitrary provider metadata.
            keys = (
                "About",
                "Copy",
                "Move",
                "DirMove",
                "Purge",
                "ChangeNotify",
                "CanHaveEmptyDirectories",
            )
            result = replace(
                result,
                features=tuple(
                    (key, raw[key]) for key in keys if type(raw.get(key)) is bool
                ),
            )
    except OperationError as exc:
        result = replace(result, issue=exc.issue)
    return result


def forget_directories(
    service: MountService, identity: str, *, confirmed: bool = False
) -> VfsDiagnostics:
    """Forget metadata only; never delete disk cache, queued data or backend files."""
    if not confirmed:
        raise OperationError(Issue.MOUNT_WRITES)
    process = service.processes.get(identity)
    observation = service.inspect(identity)
    if (
        process is None
        or service.processes.get(identity) is not process
        or not observation.ready
        or not observation.writes.clear
    ):
        raise OperationError(Issue.MOUNT_WRITES)
    before = diagnostics(service, identity)
    if before.routes is None or "vfs/forget" not in before.routes:
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    response = process.call("vfs/forget")
    if not isinstance(response.get("forgotten"), list):
        raise OperationError(Issue.RC)
    return diagnostics(service, identity)
