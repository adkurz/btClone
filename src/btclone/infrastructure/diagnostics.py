"""Allowlisted support data: never traverse configs, caches, backups or RC files."""

import io
import json
import re
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from btclone.domain.configuration import ConfigView
from btclone.domain.models import Assessment, Issue, OperationError
from btclone.domain.mounts import MountObservation
from btclone.infrastructure.activity import history
from btclone.infrastructure.config_files import write_private


def version_text(value: str) -> str:
    return value if re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", value) else "unknown"


def dependency(value: Assessment | None) -> dict[str, object]:
    """Free-form paths, identities, architecture and original output are excluded."""
    if value is None:
        return {"state": "not_checked"}
    return {
        "state": value.state.value,
        "issue": value.issue.value,
        "version": version_text(value.version),
    }


def count(value: int | None) -> int | None:
    return value if type(value) is int and 0 <= value <= 2**63 - 1 else None


def timestamp(value: str) -> str | None:
    """Retain freshness evidence without accepting arbitrary diagnostic strings."""
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone(UTC).isoformat() if parsed.tzinfo else None
    except ValueError:
        return None


def report(
    selected: Assessment | None,
    winfsp: Assessment | None,
    configuration: ConfigView,
    observations: tuple[MountObservation, ...],
) -> dict[str, object]:
    """Snapshot current observations with safe aliases, never profile/remote names."""
    binding = configuration.binding
    return {
        "schema": 1,
        "application": "btClone",
        "release_target": "1.0",
        "release_acceptance": "pending",
        "created_utc": datetime.now(UTC).isoformat(),
        "python": sys.version.split()[0],
        "platform": "windows-amd64",
        "rclone": dependency(selected),
        "winfsp": dependency(winfsp),
        "compatibility": "Selected executable and operation capabilities are validated before use; version alone is not approval.",
        "configuration": {
            "state": configuration.state.value,
            "source": binding.source.value if binding else None,
            "protection": binding.observation.protection.value if binding else None,
        },
        "mounts": [
            {
                "alias": index + 1,
                "observed_utc": timestamp(o.checked_at),
                "state": o.state.value,
                "issue": o.issue.value,
                "ready": o.ready,
                "authenticated_control": o.rc,
                "retained": o.retained,
                "queued": count(o.writes.queued),
                "uploading": count(o.writes.uploading),
                "failed": count(o.writes.failed),
                "active_transfers": count(o.writes.active_transfers),
                "cache_open": o.writes.cache_open,
                "retry_attempts": count(o.retry_attempts),
            }
            for index, o in enumerate(observations[:128])
        ],
        "limitations": [
            "VFS cache is not offline synchronization.",
            "Remote change detection depends on backend support and cache expiry.",
            "Credentials are local to this Windows user and computer.",
        ],
    }


def export_bundle(
    path: Path,
    directory: Path,
    selected: Assessment | None,
    winfsp: Assessment | None,
    configuration: ConfigView,
    observations: tuple[MountObservation, ...],
) -> Path:
    """Create a new restricted ZIP, excluding raw files and arbitrary log fields."""
    try:
        if path.suffix.casefold() != ".zip":
            raise OperationError(Issue.DIAGNOSTICS)
        payload = report(selected, winfsp, configuration, observations)
        events = [
            {
                "time": e.timestamp.astimezone(UTC).isoformat(),
                "code": e.code,
                "issue": e.issue.value,
            }
            for e in history(directory)
        ]
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("support.json", json.dumps(payload, indent=2))
            archive.writestr("activity.json", json.dumps(events, indent=2))
        write_private(path, buffer.getvalue())
        return path
    except (OSError, ValueError, OperationError) as exc:
        raise OperationError(Issue.DIAGNOSTICS) from exc
