"""Rclone decides default locations; the manager validates its tested output."""

import threading
from pathlib import Path

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_environment import config_environment
from rclone_manager.infrastructure.dependencies import local_absolute
from rclone_manager.infrastructure.process import run_probe


class ConfigLocator:
    def __init__(self, executable: Path, cwd: Path, cancel: threading.Event) -> None:
        self.executable, self.cwd, self.cancel = executable, cwd, cancel

    def discover(self) -> Path:
        output = (
            run_probe(
                self.executable,
                ("config", "file", "--ask-password=false"),
                self.cancel,
                cwd=self.cwd,
                environment=config_environment(discovery=True),
                failure=Issue.CONFIG_INVALID,
            )
            .decode("utf-8")
            .strip()
            .splitlines()
        )
        # Tested with 1.75.1; absent files have a distinct first line.
        if len(output) != 2 or output[0] not in {
            "Configuration file is stored at:",
            "Configuration file doesn't exist, but rclone will use this path:",
        }:
            raise OperationError(Issue.CONFIG_SPECIAL)
        value = output[1].strip()
        if value.casefold() in {"nul", "", ":memory:"}:
            raise OperationError(Issue.CONFIG_SPECIAL)
        path = Path(value)
        if not path.is_absolute():
            path = self.cwd / path
        return local_absolute(str(path.absolute()))
