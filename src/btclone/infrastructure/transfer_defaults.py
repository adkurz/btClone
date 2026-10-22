"""Read only public option defaults; never infer them from localized help text."""

from typing import Any, cast

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferDefaults


def parse_defaults(raw: dict[str, Any]) -> TransferDefaults:
    """Reject missing, duplicate or unsupported defaults instead of guessing."""
    main = raw.get("main")
    if not isinstance(main, list) or not 1 <= len(cast(list[Any], main)) <= 4096:
        raise OperationError(Issue.TRANSFER_DEFAULTS)
    required = {"transfers", "checkers", "max_delete", "bwlimit", "checksum"}
    found: dict[str, Any] = {}
    for item in cast(list[Any], main):
        if not isinstance(item, dict):
            raise OperationError(Issue.TRANSFER_DEFAULTS)
        row = cast(dict[str, Any], item)
        name = row.get("Name")
        if not isinstance(name, str) or name not in required:
            continue
        if name in found or "Default" not in row:
            raise OperationError(Issue.TRANSFER_DEFAULTS)
        found[name] = row["Default"]
    if found.keys() != required or found["bwlimit"] != "":
        # An empty BwTimetable means no limit. Timetables/asymmetric defaults
        # cannot be represented by this editor's constant bytes/second input.
        raise OperationError(Issue.TRANSFER_DEFAULTS)
    try:
        return TransferDefaults(
            bandwidth=0,
            transfers=found["transfers"],
            checkers=found["checkers"],
            max_delete=found["max_delete"],
            checksum=found["checksum"],
        )
    except ValueError as exc:
        raise OperationError(Issue.TRANSFER_DEFAULTS) from exc
