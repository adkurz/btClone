"""Read VFS defaults from rclone without opening a config or starting a server."""

import json
import threading
from pathlib import Path

from btclone.domain.models import Assessment, Issue, OperationError
from btclone.domain.mounts import CacheMode, VfsDefaults
from btclone.infrastructure.executable_lease import executable_lease
from btclone.infrastructure.process import run_probe

_MIB = 1024**2
_SECOND = 10**9


def parse_defaults(raw: bytes) -> VfsDefaults:
    """Convert rclone's byte counts and nanoseconds to the editor's units."""
    try:
        data = json.loads(raw)
        vfs, main = data["vfs"], data["main"]
        mode = CacheMode(vfs["CacheMode"])
        fields = {
            "max_size_mib": (vfs["CacheMaxSize"], _MIB),
            "max_age_s": (vfs["CacheMaxAge"], _SECOND),
            "min_free_mib": (vfs["CacheMinFreeSpace"], _MIB),
            "cache_poll_s": (vfs["CachePollInterval"], _SECOND),
            "write_back_s": (vfs["WriteBack"], _SECOND),
            "dir_cache_s": (vfs["DirCacheTime"], _SECOND),
            "poll_s": (vfs["PollInterval"], _SECOND),
            "buffer_mib": (main["BufferSize"], _MIB),
            "read_ahead_mib": (vfs["ReadAhead"], _MIB),
        }
        numeric: dict[str, int | None] = {}
        for key, (value, unit) in fields.items():
            if type(value) is not int:
                raise ValueError("Invalid rclone VFS default")
            if value == -1 and key == "max_size_mib":
                numeric[key] = -1
            elif value == -1 and key == "min_free_mib":
                numeric[key] = None
            elif value >= 0 and value % unit == 0:
                numeric[key] = value // unit
            else:
                raise ValueError("VFS default cannot be represented in editor units")
        return VfsDefaults(mode, numeric)
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise OperationError(Issue.CHECK_FAILED) from exc


def read_defaults(selected: Assessment, cancel: threading.Event) -> VfsDefaults:
    """Query the selected executable's in-process RC endpoint on the worker."""
    with executable_lease(Path(selected.path), selected.sha256, cancel) as executable:
        raw = run_probe(
            executable,
            (
                "rc",
                "--loopback",
                "--config",
                "NUL",  # Rclone recognizes this exact spelling as a null config.
                "--ask-password=false",
                "options/get",
                "blocks=main,vfs",
            ),
            cancel,
            failure=Issue.CHECK_FAILED,
        )
    return parse_defaults(raw)
