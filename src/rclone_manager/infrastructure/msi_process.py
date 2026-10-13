"""Parent observes an owned launch helper; only msiexec requests elevation."""

import json
import sys
import threading
from pathlib import Path

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.process import run_probe


def run_installer(state: Path, identifier: str, cancel: threading.Event) -> int:
    args = (
        ("--launch-installer", str(state), identifier)
        if getattr(sys, "frozen", False)
        else ("-m", "rclone_manager.msi_helper", str(state), identifier)
    )
    try:
        raw = run_probe(
            Path(sys.executable), args, cancel, timeout=1210, output_limit=2048
        )
        result = json.loads(raw)
        if "issue" in result:
            raise OperationError(Issue(result["issue"]))
        if type(result.get("code")) is not int:
            raise ValueError("installer outcome")
        return int(result["code"])
    except OperationError as exc:
        # Once the durable launch intent exists, a killed/timed-out helper
        # cannot prove that UAC/Windows Installer did not proceed independently.
        if exc.issue in {Issue.ELEVATION, Issue.INSTALLER}:
            raise
        raise OperationError(Issue.OUTCOME_UNKNOWN) from exc
    except (ValueError, TypeError, KeyError) as exc:
        raise OperationError(Issue.OUTCOME_UNKNOWN) from exc
