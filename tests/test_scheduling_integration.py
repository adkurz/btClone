"""Real selected rclone scheduling across all source/protection modes."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.mounts import MountService
from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.domain.scheduling import (
    OccurrenceState,
    Schedule,
    ScheduleState,
    Trigger,
    utc,
)
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.windows_clock import WindowsClock


def configured(configs, monkeypatch, source, mode):
    config, _, root = ready(configs, mode, source, monkeypatch)
    src, dst = root / "scheduled-source", root / "scheduled-target"
    src.mkdir()
    dst.mkdir()
    (src / "new.txt").write_bytes(b"scheduled exact payload")
    service = TransferService(config)
    binding = config.verified_active()
    profile = TransferProfile.new(
        binding.config_id, "scheduled", Endpoint(str(src)), Endpoint(str(dst))
    )
    service.save(profile)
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
    return scheduler, service, schedule, src, dst, config


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_daily_windows_time_and_restart(configs, monkeypatch, source, mode):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    clock = WindowsClock()
    wall = clock.local(NOW + timedelta(hours=2)).strftime("%H:%M")
    scheduler.save(replace(schedule, trigger=Trigger.DAILY, local_time=wall), NOW)
    saved = scheduler.store.schedules()[0]
    assert saved.clock_key == clock.key
    assert clock.local(utc(saved.next_at)).strftime("%H:%M") == wall
    before = Path(schedule.path).read_bytes()
    assert scheduler.tick(NOW) is None
    due = utc(saved.next_at)
    assert scheduler.tick(due)
    assert scheduler.advance(wait(service))
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert Path(schedule.path).read_bytes() == before
    restarted = Scheduler(TransferService(config))
    assert restarted.tick(due) is None
    assert restarted.store.schedules()[0].next_at == saved.following(due, clock)


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_scheduled_copy_overwrite_and_restart(configs, monkeypatch, source, mode):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    before = Path(schedule.path).read_bytes()
    assert scheduler.tick(NOW) is None
    preview = scheduler.tick(NOW + timedelta(hours=20))
    assert preview.preview
    result = wait(service)
    assert result.state == TransferState.REVIEW
    (dst / "new.txt").write_bytes(b"old destination content")
    started = scheduler.advance(result)
    assert not started.preview and not started.additions_only
    result = wait(service)
    assert scheduler.advance(result) == result
    assert result.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    assert Path(schedule.path).read_bytes() == before
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
    assert scheduler.tick(NOW + timedelta(hours=20)) is None
    restarted = Scheduler(TransferService(config))
    assert restarted.tick(NOW + timedelta(hours=20)) is None
    assert restarted.store.schedules()[0].profile == schedule.profile
    assert restarted.store.schedules()[0].automatic_run
    (src / "another.txt").write_bytes(b"second actual scheduled payload")
    (src / "new.txt").write_bytes(b"changed source payload")
    restarted.tick(NOW + timedelta(hours=22))
    result = wait(restarted.transfers)
    assert result.changed == 1
    assert not restarted.advance(result).preview
    result = wait(restarted.transfers)
    restarted.advance(result)
    assert result.state == TransferState.SUCCEEDED
    assert restarted.store.schedules()[0].state == ScheduleState.ENABLED
    assert (dst / "new.txt").read_bytes() == b"changed source payload"
    assert (dst / "another.txt").read_bytes() == b"second actual scheduled payload"
    assert Path(schedule.path).read_bytes() == before


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("kind", [TransferKind.SYNC, TransferKind.MOVE])
def test_scheduled_move_and_sync_execute_automatically(
    configs, monkeypatch, source, mode, kind
):
    scheduler, service, schedule, src, dst, _ = configured(
        configs,
        monkeypatch,
        source,
        mode,
    )
    profile = replace(
        schedule.profile, kind=kind, includes=("*.txt",), excludes=("private *.txt",)
    )
    service.save(profile)
    schedule = replace(schedule, profile=profile)
    scheduler.save(schedule, NOW)
    before = Path(schedule.path).read_bytes()
    (dst / "extra.txt").write_bytes(b"delete only for sync")
    (dst / "new.txt").write_bytes(b"replace existing content")
    (dst / "private target.txt").write_bytes(b"preserve excluded destination")
    (src / "private source.txt").write_bytes(b"preserve excluded source")
    (dst / "unmatched.md").write_bytes(b"preserve outside include")
    scheduler.tick(NOW + timedelta(hours=2))
    result = wait(service)
    assert result.state == TransferState.REVIEW
    assert result.added == 0 and result.changed == 1 and result.removed == 1
    assert not scheduler.advance(result).preview
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    assert (src / "new.txt").exists() == (kind != TransferKind.MOVE)
    assert (dst / "extra.txt").exists() == (kind != TransferKind.SYNC)
    assert (dst / "private target.txt").read_bytes() == b"preserve excluded destination"
    assert (src / "private source.txt").read_bytes() == b"preserve excluded source"
    assert not (dst / "private source.txt").exists()
    assert (dst / "unmatched.md").read_bytes() == b"preserve outside include"
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
    assert Path(schedule.path).read_bytes() == before


@pytest.mark.integration
@pytest.mark.parametrize("kind", list(TransferKind))
def test_without_automation_no_files_change(configs, monkeypatch, kind):
    scheduler, service, schedule, src, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    profile = replace(schedule.profile, kind=kind)
    service.save(profile)
    if kind == TransferKind.BISYNC:
        # Keep an unchanged baseline item so rclone's own all-files-changed
        # safeguard does not intentionally abort this review-only scenario.
        (src / "unchanged.txt").write_bytes(b"retained baseline")
        service.preview(profile.profile_id, bisync_resync="default")
        review = wait(service)
        service.execute(review.run_id, confirmed=True)
        assert wait(service).state == TransferState.SUCCEEDED
    scheduler.save(replace(schedule, profile=profile, automatic_run=False), NOW)
    (dst / "extra.txt").write_bytes(b"retain without consent")
    (dst / "new.txt").write_bytes(b"retain existing content")
    scheduler.tick(NOW + timedelta(hours=2))
    result = wait(service)
    scheduler.advance(result)
    assert (src / "new.txt").read_bytes() == b"scheduled exact payload"
    assert (dst / "new.txt").read_bytes() == b"retain existing content"
    assert (dst / "extra.txt").exists()
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].state == OccurrenceState.REVIEW


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_scheduled_review_runs_with_independent_mount(configs, monkeypatch, mode):
    scheduler, service, schedule, _, dst, config = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    scheduler.save(replace(schedule, automatic_run=False), NOW)
    backend = dst.parent / "mount-content"
    backend.mkdir()
    result = service.remotes.begin("mounted", "local", {})
    remote = next(row for row in result.remotes if row.name == "mounted")
    profile = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "Separate", str(backend)
    )
    mounts = MountService(config)
    mounts.save(profile)
    try:
        assert mounts.start(profile.profile_id).ready
        assert scheduler.tick(NOW + timedelta(hours=2)).preview
        preview = wait(service)
        assert preview.state == TransferState.REVIEW
        scheduler.advance(preview)
        assert scheduler.store.history()[0].state == OccurrenceState.REVIEW
        assert not list(dst.iterdir())
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(preview.run_id, confirmed=True, mounts_confirmed=True)
        assert (
            mounts.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
    finally:
        if service.active():
            service.cancel.set()
            wait(service)
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)


@pytest.mark.integration
def test_completed_preview_waits_for_modal_then_runs_without_review(
    configs, monkeypatch
):
    scheduler, service, schedule, _, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    scheduler.tick(NOW + timedelta(hours=2))
    preview = wait(service)
    assert preview.state == TransferState.REVIEW
    assert scheduler.advance(preview, allow_launch=False) is None
    assert not service.active() and not list(dst.iterdir())
    assert scheduler.advance(service.poll(), allow_launch=False) is None
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    execution = scheduler.advance(service.poll())
    assert not execution.preview
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    assert scheduler.pending_preview is None and scheduler.current is None
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED


@pytest.mark.integration
def test_changed_profile_and_missing_source_pause(configs, monkeypatch):
    scheduler, service, schedule, src, dst, config = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    service.save(replace(schedule.profile, name="edited after consent"))
    with pytest.raises(OperationError):
        scheduler.tick(NOW + timedelta(hours=2))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert not list(dst.iterdir())
    service.save(schedule.profile)
    scheduler.save(schedule, NOW + timedelta(hours=2))
    Path(schedule.path).rename(Path(schedule.path).with_suffix(".retained"))
    with pytest.raises(OperationError):
        scheduler.tick(NOW + timedelta(hours=4))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].issue != Issue.NONE
    assert not service.active()


@pytest.mark.integration
def test_automatic_sync_failure_pauses_without_retry(configs, monkeypatch):
    scheduler, service, schedule, _, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    profile = replace(schedule.profile, kind=TransferKind.SYNC, max_delete=0)
    service.save(profile)
    scheduler.save(replace(schedule, profile=profile), NOW)
    scheduler.tick(NOW + timedelta(hours=2))
    preview = wait(service)
    assert preview.state == TransferState.REVIEW
    # A destination change after preview must still respect rclone's live limit.
    (dst / "retain.txt").write_bytes(b"deletion limit still applies")
    scheduler.advance(preview)
    failed = wait(service)
    scheduler.advance(failed)
    assert failed.state == TransferState.FAILED and failed.issue != Issue.NONE
    assert (dst / "retain.txt").read_bytes() == b"deletion limit still applies"
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].state == OccurrenceState.FAILED
    assert scheduler.tick(NOW + timedelta(days=2)) is None


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_current_protection_conversion_and_missing_credential_pause(
    configs, monkeypatch, source
):
    from btclone.application.config_transactions import ConfigTransactions

    scheduler, service, schedule, _, dst, config = configured(
        configs, monkeypatch, source, ConfigProtectionMode.ENCRYPTED
    )
    tx = ConfigTransactions(config)
    tx.change_protection(ConfigProtectionMode.PLAINTEXT)
    with monkeypatch.context() as guarded:
        guarded.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext scheduled run accessed keyring"),
        )
        scheduler.tick(NOW + timedelta(hours=2))
        preview = wait(service)
        execution = scheduler.advance(preview)
        assert not execution.preview and not execution.additions_only
        completed = wait(service)
        assert completed.state == TransferState.SUCCEEDED
        scheduler.advance(completed)
    assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    encrypted = tx.change_protection(
        ConfigProtectionMode.ENCRYPTED, "new explicit test password!"
    )
    original = Path(schedule.path).read_bytes()
    config.secrets.delete(encrypted.binding.credential)
    with pytest.raises(OperationError):
        scheduler.tick(NOW + timedelta(hours=4))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert (
        config.repository.active().observation.protection
        == ConfigProtectionMode.ENCRYPTED
    )
    assert Path(schedule.path).read_bytes() == original
    assert not service.active()


@pytest.mark.integration
def test_windows_logon_identity_stable_and_not_a_credential():
    from btclone.infrastructure.logon import logon_identity

    assert logon_identity() == logon_identity()
    assert logon_identity().rsplit(":", 1)[1].isdigit()


@pytest.mark.integration
def test_restart_after_reserved_preview_never_replays(configs, monkeypatch):
    scheduler, service, schedule, _, dst, config = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    scheduler.tick(NOW + timedelta(hours=2))
    wait(service)
    # Simulate restart after the real preview exited, before advancing intent.
    restarted = Scheduler(TransferService(config))
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.store.history()[0].state == OccurrenceState.INTERRUPTED
    assert restarted.tick(NOW + timedelta(days=10)) is None
    assert not list(dst.iterdir())


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_deleted_profile_removes_schedule_without_touching_files_or_history(
    configs, monkeypatch, mode
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    scheduler.tick(NOW + timedelta(hours=2))
    scheduler.advance(wait(service))
    scheduler.advance(wait(service))
    history = scheduler.store.history()
    before = Path(schedule.path).read_bytes()
    assert history[0].state == OccurrenceState.SUCCEEDED
    service.delete(schedule.schedule_id)
    scheduler.reconcile_profiles()
    assert service.profiles() == () and scheduler.store.schedules() == ()
    assert scheduler.store.history() == history
    assert (
        (src / "new.txt").read_bytes()
        == (dst / "new.txt").read_bytes()
        == b"scheduled exact payload"
    )
    assert Path(schedule.path).read_bytes() == before
    restarted = Scheduler(TransferService(config))
    assert restarted.store.history() == history
    assert restarted.tick(NOW + timedelta(days=2)) is None
