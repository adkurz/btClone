"""Real rclone Bisync, disposable local/alias data and both protection modes."""

import hashlib
import json
import os
from dataclasses import asdict, replace
from datetime import timedelta
from pathlib import Path
from shutil import copy2

import pytest
from test_crypt_remotes_integration import ready
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.bisync import BisyncOptions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.bisync_runtime import BisyncPreview, work_directory
from btclone.infrastructure.config_files import restricted
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.paths import prepare_private_directory


def configured(configs, monkeypatch, source, mode):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    first, second = root / "path1", root / "path2"
    first.mkdir()
    second.mkdir()
    remotes.begin("bisync-target", "alias", {"remote": str(second)})
    row = next(row for row in remotes.list() if row.name == "bisync-target")
    binding = config.verified_active()
    profile = replace(
        TransferProfile.new(
            binding.config_id,
            "Bisync",
            Endpoint(str(first)),
            Endpoint("", row.remote_id),
        ),
        kind=TransferKind.BISYNC,
    )
    service = TransferService(config)
    service.save(profile)
    return service, profile, first, second, root


def execute(service, profile, *, resync=""):
    service.preview(profile.profile_id, bisync_resync=resync)
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    assert isinstance(service.preview_catalog, BisyncPreview)
    assert service.preview_catalog.complete
    service.execute(review.run_id, confirmed=True)
    completed = wait(service)
    assert completed.state == TransferState.SUCCEEDED, completed
    return completed


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_initialization_two_way_updates_deletions_and_restart(
    configs, monkeypatch, source, mode
):
    service, profile, first, second, _ = configured(configs, monkeypatch, source, mode)
    binding = service.configurations.verified_active()
    config_bytes = Path(binding.path).read_bytes()
    for i in range(4):
        (first / f"first-{i}.txt").write_bytes(b"from path one")
        (second / f"second-{i}.txt").write_bytes(b"from path two")
    service.preview(profile.profile_id)
    failed = wait(service)
    assert failed.state == TransferState.FAILED and failed.diagnostics
    assert not (second / "first-0.txt").exists()
    service.preview(profile.profile_id, bisync_resync="default")
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    assert not (second / "first-0.txt").exists()
    # A resync dry-run must not initialize the actual baseline.
    service.revoke_review(review.run_id)
    service.preview(profile.profile_id)
    assert wait(service).state == TransferState.FAILED
    initial = execute(service, profile, resync="default")
    assert initial.bisync_resync == "default"
    assert {p.name for p in first.iterdir()} == {p.name for p in second.iterdir()}
    work = work_directory(
        Path(service.configurations.repository.directory),
        initial,
        initial.source,
        initial.destination,
        local_roots=(str(first.resolve()), str(second.resolve())),
    )
    assert restricted(work) and list(work.glob("*.lst"))
    old = {p.name: p.read_bytes() for p in work.glob("*.lst")}
    service.preview(profile.profile_id)
    assert wait(service).state == TransferState.REVIEW
    assert old == {p.name: p.read_bytes() for p in work.glob("*.lst")}
    service.revoke_review(service.review[0].run_id)
    service = TransferService(service.configurations)
    (first / "first-0.txt").write_bytes(b"changed on path one")
    (second / "second-0.txt").write_bytes(b"changed on path two with different size")
    (first / "second-1.txt").unlink()
    (second / "first-1.txt").unlink()
    completed = execute(service, profile)
    assert completed.bisync_resync == ""
    assert (second / "first-0.txt").read_bytes() == b"changed on path one"
    assert (
        first / "second-0.txt"
    ).read_bytes() == b"changed on path two with different size"
    assert not (second / "second-1.txt").exists()
    assert not (first / "first-1.txt").exists()
    assert Path(binding.path).read_bytes() == config_bytes
    assert service.profiles() == (profile,)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_conflicts_default_keeps_both_and_explicit_resync_preference(
    configs, monkeypatch, mode
):
    service, profile, first, second, _ = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    (first / "conflict.txt").write_bytes(b"initial")
    (first / "stable.txt").write_bytes(b"unchanged")
    execute(service, profile, resync="default")
    (first / "conflict.txt").write_bytes(b"path one changed")
    (second / "conflict.txt").write_bytes(b"path two changed differently")
    os.utime(first / "conflict.txt", (1800000100, 1800000100))
    os.utime(second / "conflict.txt", (1800000200, 1800000200))
    execute(service, profile)
    assert {p.read_bytes() for p in first.glob("conflict*")} == {
        b"path one changed",
        b"path two changed differently",
    }
    assert {p.read_bytes() for p in second.glob("conflict*")} == {
        b"path one changed",
        b"path two changed differently",
    }
    (first / "preferred.txt").write_bytes(b"path1")
    (second / "preferred.txt").write_bytes(b"path two wins")
    execute(service, profile, resync="path2")
    assert (first / "preferred.txt").read_bytes() == b"path two wins"


@pytest.mark.integration
def test_real_deletion_guard_force_and_changed_filters_never_auto_resync(
    configs, monkeypatch
):
    service, profile, first, second, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    for i in range(10):
        (first / f"file-{i}.txt").write_text(str(i))
    execute(service, profile, resync="default")
    for i in range(6):
        (first / f"file-{i}.txt").unlink()
    service.preview(profile.profile_id)
    failed = wait(service)
    assert failed.state == TransferState.FAILED
    assert len(list(second.iterdir())) == 10
    assert not service.review
    # User can deliberately override rclone's own guard; btClone adds no cap.
    profile = replace(profile, bisync=BisyncOptions(force=True))
    service.save(profile)
    execute(service, profile)
    assert len(list(second.iterdir())) == 4
    profile = replace(profile, excludes=("*.tmp",))
    service.save(profile)
    service.preview(profile.profile_id)
    assert wait(service).state == TransferState.FAILED
    assert len(list(second.iterdir())) == 4
    execute(service, profile, resync="default")


@pytest.mark.integration
def test_real_mixed_bisync_filters_keep_old_baseline_and_require_resync(
    configs, monkeypatch
):
    service, profile, first, second, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    profile = replace(profile, includes=("*.txt",), excludes=("private.txt",))
    service.save(profile)
    (first / "initial.txt").write_bytes(b"baseline")
    (first / "private.txt").write_bytes(b"included by old ordering")

    # Reproduce the previous work directory and initialize it with the old CLI.
    source, destination = str(first), "bisync-target:"
    legacy_scope = [
        source,
        destination,
        (str(first.resolve()), str(second.resolve())),
        asdict(profile.source),
        asdict(profile.destination),
        profile.includes,
        profile.excludes,
        profile.checksum,
        profile.bisync.compare,
    ]
    key = hashlib.sha256(
        json.dumps(legacy_scope, ensure_ascii=False).encode()
    ).hexdigest()
    configs_service = service.configurations
    work = configs_service.repository.directory
    for part in ("bisync", profile.config_id, profile.profile_id, key):
        work /= part
        prepare_private_directory(work)
    command(
        configs_service.context(configs_service.verified_active()),
        (
            "bisync",
            source,
            destination,
            "--resync",
            "--workdir",
            str(work),
            "--include",
            "*.txt",
            "--exclude",
            "private.txt",
        ),
        configs_service.cancel,
    )
    retained = {path.name: path.read_bytes() for path in work.glob("*.lst")}
    assert len(retained) == 2
    assert (second / "private.txt").read_bytes() == b"included by old ordering"
    (first / "private.txt").unlink()

    service.preview(profile.profile_id)
    assert wait(service).state == TransferState.FAILED
    assert not service.review
    assert isinstance(service.preview_catalog, BisyncPreview)
    assert service.preview_catalog.directory != work
    execute(service, profile, resync="default")
    (first / "next.txt").write_bytes(b"copy using the new baseline")
    execute(service, profile)
    assert (second / "next.txt").read_bytes() == b"copy using the new baseline"
    assert (second / "private.txt").read_bytes() == b"included by old ordering"
    assert {path.name: path.read_bytes() for path in work.iterdir()} == retained


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_backups_on_both_sides_and_overlap_rejection(configs, monkeypatch, mode):
    service, profile, first, second, root = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    for name in ("a.txt", "b.txt"):
        (first / name).write_bytes(b"original")
    execute(service, profile, resync="default")
    # An alias and a direct local backup can share the effective filesystem.
    # Do not require matching endpoint UUIDs as an artificial restriction.
    profile = replace(
        profile,
        source_backup=Endpoint(str(root / "backup1")),
        backup=Endpoint(str(root / "backup2")),
    )
    service.save(profile)
    (first / "a.txt").write_bytes(b"replacement from path1")
    (second / "b.txt").write_bytes(b"replacement from path2")
    completed = execute(service, profile)
    assert (root / "backup1" / completed.run_id / "b.txt").read_bytes() == b"original"
    assert (root / "backup2" / completed.run_id / "a.txt").read_bytes() == b"original"
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        service.save(replace(profile, source_backup=Endpoint(str(first / "overlap"))))


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_scheduled_bisync_requires_initialization_then_propagates_both_ways(
    configs, monkeypatch, mode
):
    service, profile, first, second, _ = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    (first / "initial.txt").write_bytes(b"baseline")
    binding = service.configurations.verified_active()
    scheduler = Scheduler(service)
    schedule = Schedule(
        profile,
        binding.source,
        binding.path,
        binding.cwd,
        binding.location_context,
        automatic_run=True,
        state=ScheduleState.ENABLED,
    )
    scheduler.save(schedule, NOW)
    assert scheduler.tick(NOW + timedelta(hours=2))
    failed = wait(service)
    scheduler.advance(failed)
    assert failed.state == TransferState.FAILED
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert not (second / "initial.txt").exists()
    execute(service, profile, resync="default")
    (first / "one.txt").write_bytes(b"path1")
    (second / "two.txt").write_bytes(b"path2")
    scheduler.save(schedule, NOW + timedelta(hours=2))
    assert scheduler.tick(NOW + timedelta(hours=4))
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    assert scheduler.advance(review)
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert completed.bisync_resync == ""
    assert (first / "two.txt").read_bytes() == b"path2"
    assert (second / "one.txt").read_bytes() == b"path1"
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED


@pytest.mark.integration
def test_real_baseline_replacement_revokes_review_without_writing(configs, monkeypatch):
    service, profile, first, second, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    (first / "initial.txt").write_bytes(b"baseline")
    execute(service, profile, resync="default")
    (first / "new.txt").write_bytes(b"must not transfer with changed baseline")
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW
    catalog = service.preview_catalog
    assert isinstance(catalog, BisyncPreview)
    listing = next(catalog.directory.glob("*.path1.lst"))
    listing.write_bytes(b"changed by another writer")
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, confirmed=True)
    assert not service.active() and service.review is None
    assert not (second / "new.txt").exists()


@pytest.mark.integration
def test_real_cancelled_bisync_keeps_state_and_requires_explicit_recovery(
    configs, monkeypatch
):
    service, profile, first, second, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    for i in range(250):
        (first / f"file-{i}.txt").write_bytes(b"cancellation fixture")
    service.preview(profile.profile_id, bisync_resync="default")
    service.cancel.set()
    cancelled = wait(service)
    assert cancelled.state == TransferState.CANCELLED
    assert service.review is None and not service.active()
    assert len(list(first.iterdir())) == 250 and not list(second.iterdir())
    state = Path(service.configurations.repository.directory) / "bisync"
    assert state.is_dir()
    service.preview(profile.profile_id)
    failed = wait(service)
    assert failed.state == TransferState.FAILED and failed.bisync_resync == ""


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_local_alias_repointing_never_reuses_the_old_baseline(
    configs, monkeypatch, mode
):
    from btclone.application.remotes import RemoteService

    service, profile, first, second, root = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    for i in range(8):
        (first / f"file-{i}.txt").write_bytes(b"old baseline")
    execute(service, profile, resync="default")
    third = root / "new-target"
    third.mkdir()
    for item in second.iterdir():
        copy2(item, third / item.name)
    (third / "must-survive.txt").write_bytes(b"new unrelated tree")
    (first / "file-0.txt").unlink()
    remotes = RemoteService(service.configurations)
    row = next(
        r for r in remotes.list() if r.remote_id == profile.destination.remote_id
    )
    remotes.begin(row.name, "alias", {"remote": str(third)}, remote=row)
    service.preview(profile.profile_id)
    failed = wait(service)
    assert failed.state == TransferState.FAILED and service.review is None
    assert (third / "must-survive.txt").read_bytes() == b"new unrelated tree"
    assert (third / "file-0.txt").read_bytes() == b"old baseline"
    assert (second / "file-0.txt").read_bytes() == b"old baseline"
    assert not (first / "must-survive.txt").exists()
