"""Read Bisync choice defaults from the selected executable's CLI help.

Bisync does not register an options/info block. Its native flag help exposes
these defaults instead; reject unsupported or ambiguous output rather than
substituting btClone defaults. Help probes need no configuration or credentials.
"""

import re
import threading

from btclone.domain.bisync import RESYNC_MODES, BisyncOptions
from btclone.domain.configuration import LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.process import run_probe

CHOICES = ("conflict_resolve", "conflict_loser", "check_sync")
LIMIT = 262144


def parse_bisync_defaults(raw: bytes) -> BisyncOptions:
    """Accept only explicit, supported defaults attached to the required flags."""
    if len(raw) > LIMIT:
        raise OperationError(Issue.TRANSFER_DEFAULTS)
    try:
        help_text = raw.decode("utf-8", errors="strict")
        found: dict[str, str] = {}
        for line in help_text.splitlines():
            flag = re.match(r"^\s+--([a-z-]+)\s+", line)
            if flag is None:
                continue
            key = flag[1].replace("-", "_")
            if key not in CHOICES:
                continue
            defaults = re.findall(
                r'\(default(?:: | )(?:"([^"\r\n]*)"|([^()\r\n]*))\)', line
            )
            if key in found or not defaults:
                raise ValueError("Missing or duplicate Bisync default")
            # Cobra's final flag default takes precedence over prose examples.
            value = defaults[-1][0] or defaults[-1][1]
            if not value:
                raise ValueError("Empty Bisync choice default")
            found[key] = value
        if set(found) != set(CHOICES):
            raise ValueError("Incomplete Bisync defaults")
        return BisyncOptions(
            conflict_resolve=found["conflict_resolve"],
            conflict_loser=found["conflict_loser"],
            check_sync=found["check_sync"],
        )
    except (UnicodeError, ValueError) as exc:
        raise OperationError(Issue.TRANSFER_DEFAULTS) from exc


def _read_help(context: LaunchContext, cancel: threading.Event) -> bytes:
    with verified_executable(context, cancel) as executable:
        return run_probe(
            executable,
            ("bisync", "--help"),
            cancel,
            output_limit=LIMIT,
            failure=Issue.TRANSFER_DEFAULTS,
        )


def read_bisync_defaults(
    context: LaunchContext, cancel: threading.Event
) -> BisyncOptions:
    """Bound a read-only worker probe to the held selected executable identity."""
    return parse_bisync_defaults(_read_help(context, cancel))


def read_resync_default(context: LaunchContext, cancel: threading.Event) -> str | None:
    """Read the mode implied by --resync from that flag's help."""
    try:
        help_text = _read_help(context, cancel).decode("utf-8", errors="strict")
    except OperationError as exc:
        if exc.issue == Issue.CANCELLED:
            raise
        return None
    except UnicodeError:
        return None
    flags = re.findall(
        r"^[ \t]+(?:-\w,[ \t]+)?--resync[ \t]+([^\r\n]+)",
        help_text,
        re.MULTILINE,
    )
    if len(flags) != 1:
        return None
    modes: list[str] = re.findall(
        r"\bEquivalent to --resync-mode ([a-z][a-z0-9]*)\.", flags[0]
    )
    if len(modes) == 1 and modes[0] in RESYNC_MODES[1:]:
        return modes[0]
    return None
