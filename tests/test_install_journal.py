"""Real private SQLite and handle-based cleanup in disposable workspace roots."""

import os
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

from btclone.domain.installation import Dependency, InstallRecord, InstallRun, Stage
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.installation_store import InstallationStore
from btclone.infrastructure.owned_files import (
    dispose_leaf,
    held_directory,
    held_file,
)
from btclone.infrastructure.settings import SqliteSettings


def setup(workspace):
    """Write a legacy journal fixture without an installer or installation files."""
    store = InstallationStore(workspace)
    directory = workspace / "legacy-staging" / str(uuid4())
    directory.mkdir(parents=True)
    destination = workspace / "programs/rclone.exe"
    destination.parent.mkdir()
    run = InstallRun(
        str(uuid4()),
        Dependency.RCLONE,
        Stage.CHECKING,
        str(directory),
        str(destination),
    )
    store.save_run(run)
    return store, None, run


def test_journal_serializes_runs_and_does_not_migrate_preferences(workspace):
    preferences = SqliteSettings(workspace)
    before = preferences.path.read_bytes()
    store, _, run = setup(workspace)
    assert InstallationStore(workspace).runs() == (run,)
    second = replace(run, id="other-run")
    with pytest.raises(OperationError) as failure:
        store.save_run(second)
    assert failure.value.issue == Issue.OUTCOME_UNKNOWN
    store.save_run(replace(run, stage=Stage.UNKNOWN))
    assert store.runs()[0].stage == Stage.UNKNOWN
    record = InstallRecord(
        Dependency.RCLONE, "1.75.1", run.destination, "app_assisted", "a" * 64
    )
    store.finish(replace(run, stage=Stage.READY), record)
    assert store.runs() == () and store.records() == (record,)
    assert preferences.path.read_bytes() == before


def test_held_handles_reject_replacement_hardlinks_and_nonempty_delete(workspace):
    _, _, run = setup(workspace)
    directory = Path(run.directory)
    target = directory / "artifact.bin"
    target.write_bytes(b"original")
    with held_file(target):
        with pytest.raises(OSError):
            target.write_bytes(b"replacement")
        with pytest.raises(OSError):
            target.rename(directory / "moved")
    alias = directory / "alias"
    os.link(target, alias)
    with pytest.raises(OperationError):
        dispose_leaf(target)
    with pytest.raises(OperationError), held_file(target):
        pass
    with held_directory(directory), pytest.raises(OSError):
        directory.rename(directory.with_name("replaced"))
    with pytest.raises(OperationError):
        dispose_leaf(directory, directory=True)
    assert target.read_bytes() == alias.read_bytes() == b"original"


def test_finish_missing_run_rolls_back_record(workspace):
    store, _, run = setup(workspace)
    record = InstallRecord(
        Dependency.RCLONE, "1.75.1", run.destination, "app_assisted", "a" * 64
    )
    with pytest.raises(OperationError):
        store.finish(replace(run, id="missing"), record)
    assert store.records() == ()


@pytest.mark.integration
def test_legacy_discovery_preserves_pending_runs_and_executable(
    workspace, external_rclone, monkeypatch
):
    import shutil
    import threading

    from btclone.infrastructure.dependencies import WindowsDependencies

    store, _, run = setup(workspace)
    executable = Path(run.destination)
    shutil.copyfile(external_rclone, executable)
    record = InstallRecord(
        Dependency.RCLONE, "legacy-version", str(executable), "app_assisted", "a" * 64
    )
    store.finish(replace(run, stage=Stage.READY), record)
    pending = replace(run, id=str(uuid4()), stage=Stage.UNKNOWN)
    store.save_run(pending)
    marker = Path(run.directory) / "keep-staging"
    marker.write_bytes(b"retained installer evidence")
    before = store.path.read_bytes()
    stat = executable.stat()
    legacy = InstallationStore(workspace, read_only=True)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda _: ()
    )
    probe = WindowsDependencies(threading.Event(), legacy)
    assert probe.candidates() == (str(executable),)
    assert probe.rclone(str(executable)).state.value == "ready"
    assert legacy.runs() == (pending,)
    assert store.path.read_bytes() == before
    assert executable.stat().st_mtime_ns == stat.st_mtime_ns
    assert marker.read_bytes() == b"retained installer evidence"
    with pytest.raises(OperationError, match="state_storage"):
        legacy.save_run(replace(pending, stage=Stage.READY))
    assert store.path.read_bytes() == before


def test_readonly_legacy_store_never_creates_a_database(workspace):
    workspace.mkdir(parents=True)
    with pytest.raises(OperationError, match="state_storage"):
        InstallationStore(workspace, read_only=True)
    assert not (workspace / "dependency-installations.sqlite3").exists()
