"""Bounded tree validation cannot treat links, unreadable trees or limits as safe."""

import threading
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_transfers import profile, run
from transfer_link_helpers import junction

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferKind
from btclone.infrastructure import transfer_local, transfer_process
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.transfer_local import require_local_options, validate_trees


@pytest.mark.parametrize("option", ["copy_links", "links"])
@pytest.mark.parametrize("value", ["true", "1", "t", "T", "TRUE", "True", "unknown"])
def test_link_options_are_refused(option, value):
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        require_local_options({option: value})


@pytest.mark.parametrize("value", ["", "0", "f", "F", "FALSE", "false", "False"])
def test_false_options_are_preserved(value):
    require_local_options({"copy_links": value, "links": value})


@pytest.mark.parametrize("dangling", [False, True])
def test_native_descendant_and_dangling_junctions_are_not_followed(workspace, dangling):
    prepare_directory(workspace)
    root, target = workspace / "root", workspace / "outside"
    root.mkdir()
    target.mkdir()
    nested = root / "ordinary"
    nested.mkdir()
    with junction(nested / "junction", target):
        if dangling:
            target.rmdir()
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            validate_trees((str(root),))


@pytest.mark.parametrize("limit", ["entries", "pending", "depth", "time", "cancel"])
def test_work_limits_refuse_without_mutating_tree(workspace, monkeypatch, limit):
    prepare_directory(workspace)
    (workspace / "nested").mkdir()
    payload = workspace / "nested" / "payload"
    payload.write_bytes(b"preserved")
    cancel = threading.Event()
    if limit == "cancel":
        cancel.set()
    else:
        monkeypatch.setattr(
            transfer_local,
            {
                "entries": "MAX_ENTRIES",
                "pending": "MAX_PENDING",
                "depth": "MAX_DEPTH",
                "time": "SCAN_SECONDS",
            }[limit],
            0,
        )
    with pytest.raises(
        OperationError,
        match=Issue.CANCELLED if limit == "cancel" else Issue.TRANSFER_INPUT,
    ):
        validate_trees((str(workspace),), cancel)
    assert payload.read_bytes() == b"preserved"


def test_unreadable_and_changing_descendants_fail_closed(workspace, monkeypatch):
    prepare_directory(workspace)
    for error in (PermissionError("private"), FileNotFoundError("changed")):
        monkeypatch.setattr(transfer_local.os, "scandir", MagicMock(side_effect=error))
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            validate_trees((str(workspace),))


def test_mid_scan_cancellation_closes_enumerator(workspace, monkeypatch):
    prepare_directory(workspace)
    cancel = threading.Event()
    closed = []

    @contextmanager
    def entries(path):
        def walk():
            cancel.set()
            yield SimpleNamespace()

        try:
            yield walk()
        finally:
            closed.append(True)

    monkeypatch.setattr(transfer_local.os, "scandir", entries)
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        validate_trees((str(workspace),), cancel)
    assert closed == [True]


def test_ordinary_and_missing_roots_remain_usable(workspace):
    prepare_directory(workspace)
    (workspace / "nested").mkdir()
    (workspace / "nested" / "content").write_bytes(b"ordinary")
    validate_trees((str(workspace), str(workspace), str(workspace / "future")))


@pytest.mark.parametrize("during", ["local-scan", "bisync-workdir"])
def test_config_is_rechecked_after_launch_preparation(monkeypatch, tmp_path, during):
    changed = []

    @contextmanager
    def executable(*args):
        yield Path("C:/rclone.exe")

    def workdir(*args, **kwargs):
        changed.append(True)
        return tmp_path

    monkeypatch.setattr(transfer_process, "verified_executable", executable)
    job = run()
    if during == "local-scan":
        monkeypatch.setattr(
            transfer_process,
            "validate_trees",
            lambda *args, **kwargs: changed.append(True),
        )
    else:
        job = run(profile=replace(profile(), kind=TransferKind.BISYNC))
        monkeypatch.setattr(transfer_process, "work_directory", workdir)
    monkeypatch.setattr(
        transfer_process, "observe", lambda path: "new" if changed else "old"
    )
    popen = MagicMock(side_effect=AssertionError("Stale configuration launch"))
    monkeypatch.setattr(transfer_process.subprocess, "Popen", popen)
    process = transfer_process.TransferProcess(
        SimpleNamespace(
            binding=SimpleNamespace(path="C:/config", observation="old"),
            state_directory=str(tmp_path),
        ),
        job,
    )
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        process.start("source", "destination", "", threading.Event())
    assert changed == [True]
    if during == "local-scan":
        assert process.catalog is None
    popen.assert_not_called()
