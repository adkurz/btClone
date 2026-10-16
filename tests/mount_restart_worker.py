"""Disposable child manager deliberately exiting with a real pending VFS upload."""

import json
import os
import sys
import threading
import time
from pathlib import Path

from btclone.application.configurations import ConfigBindingService
from btclone.application.mounts import MountService
from btclone.domain.configuration import ConfigState
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies


def main() -> None:
    settings = json.loads(sys.argv[1])
    cancel = threading.Event()
    config = ConfigBindingService(
        ConfigRepository(Path(settings["state"])),
        WindowsCredentialStore(),
        cancel,
        Path(settings["private"]),
        namespace=settings["namespace"],
    )
    config.executable = WindowsDependencies(cancel).rclone(settings["executable"])
    assert config.reload(startup=True).state == ConfigState.READY
    mounts = MountService(config)
    identity = settings["profile"]
    result = mounts.start(identity)
    assert result.ready
    target = Path(result.target + "\\" if len(result.target) == 2 else result.target)
    (target / "pending.txt").write_text(
        "survives manager termination", encoding="utf-8"
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if mounts.inspect(identity).writes.queued:
            # No normal stop, finalizer or in-memory service survives this exit.
            os._exit(0)
        time.sleep(0.1)
    raise AssertionError("The real pending upload was not observed")


if __name__ == "__main__":
    main()
