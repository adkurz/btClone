"""Real private SQLite and handle-based cleanup in disposable workspace roots."""

import os
from dataclasses import replace
from pathlib import Path

import pytest

from rclone_manager.domain.installation import Dependency, InstallRecord, Offer, Stage
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.installation_files import InstallationFiles
from rclone_manager.infrastructure.installation_store import InstallationStore
from rclone_manager.infrastructure.manifest import approved_artifacts
from rclone_manager.infrastructure.owned_files import (
    dispose_leaf,
    held_directory,
    held_file,
)
from rclone_manager.infrastructure.settings import SqliteSettings


def setup(workspace):
    store = InstallationStore(workspace)
    files = InstallationFiles(workspace, workspace / "programs")
    artifact = approved_artifacts()[Dependency.RCLONE]
    run = files.prepare(
        Offer(artifact, str(files.destination(artifact.version) / "rclone.exe"))
    )
    store.save_run(run)
    return store, files, run


def test_journal_serializes_runs_and_does_not_migrate_preferences(workspace):
    preferences = SqliteSettings(workspace)
    before = preferences.path.read_bytes()
    store, files, run = setup(workspace)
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
    files.cleanup(run)


def test_cleanup_rejects_unknown_files_and_destination_substitution(workspace):
    store, files, run = setup(workspace)
    directory = Path(run.directory)
    unknown = directory / "user-data"
    unknown.write_bytes(b"preserve")
    with pytest.raises(OperationError):
        files.cleanup(run)
    assert unknown.read_bytes() == b"preserve"
    with pytest.raises(OperationError):
        files.cleanup(replace(run, directory=str(workspace)))
    assert store.runs() == (run,)


def test_cleanup_deletes_only_fixed_opened_leaves(workspace):
    _, files, run = setup(workspace)
    directory = Path(run.directory)
    (directory / "artifact.part").write_bytes(b"partial")
    committed = Path(run.destination).parent
    committed.mkdir()
    (committed / "keep.txt").write_bytes(b"external")
    files.cleanup(run)
    assert not directory.exists()
    assert (committed / "keep.txt").read_bytes() == b"external"


def test_held_handles_reject_replacement_hardlinks_and_nonempty_delete(workspace):
    _, files, run = setup(workspace)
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
