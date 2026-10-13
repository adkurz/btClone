"""Failed migrations retain original schema/data and private backup evidence."""

import sqlite3
from types import SimpleNamespace

import pytest

from rclone_manager.domain.models import OperationError
from rclone_manager.infrastructure.config_repository import backup_schema_v1
from rclone_manager.infrastructure.paths import prepare_directory


@pytest.mark.parametrize("fault", ["limit", "timeout", "invalid_copy"])
def test_bounded_migration_backups_retained(workspace, monkeypatch, fault):
    prepare_directory(workspace)
    if fault == "limit":
        for index in range(5):
            (workspace / f"configurations-v1-{index}.sqlite3.backup").write_bytes(
                b"retained"
            )
        source = SimpleNamespace()
    elif fault == "timeout":
        times = iter((0, 11))
        monkeypatch.setattr(
            "rclone_manager.infrastructure.config_repository.time.monotonic",
            lambda: next(times),
        )
        source = SimpleNamespace(
            backup=lambda destination, **kwargs: kwargs["progress"](5, 1, 1)
        )
    else:
        source = sqlite3.connect(":memory:")
    try:
        with pytest.raises(OperationError):
            backup_schema_v1(source, workspace)
        copies = tuple(workspace.glob("*.sqlite3.backup"))
        assert len(copies) == (5 if fault == "limit" else 1)
        assert all(path.exists() for path in copies)
    finally:
        if fault == "invalid_copy":
            source.close()
