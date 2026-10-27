"""Real selected rclone scheduling across all source/protection modes."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from test_phase5_remotes import ready
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)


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
        automatic_copy=True,
        state=ScheduleState.ENABLED,
    )
    scheduler.save(schedule, NOW)
    return scheduler, service, schedule, src, dst, config


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_scheduled_addition_restart_and_post_preview_overwrite_race(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    before = Path(schedule.path).read_bytes()
    assert scheduler.tick(NOW) is None
    preview = scheduler.tick(NOW + timedelta(hours=20))
    assert preview.preview
    result = wait(service)
    assert result.state == TransferState.REVIEW
    (dst / "new.txt").write_bytes(b"independent writer wins")
    started = scheduler.advance(result)
    assert not started.preview and started.additions_only
    result = wait(service)
    assert scheduler.advance(result) == result
    assert result.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == b"independent writer wins"
    assert Path(schedule.path).read_bytes() == before
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
    assert scheduler.tick(NOW + timedelta(hours=20)) is None
    restarted = Scheduler(TransferService(config))
    assert restarted.tick(NOW + timedelta(hours=20)) is None
    assert restarted.store.schedules()[0].profile == schedule.profile
    (src / "another.txt").write_bytes(b"second actual scheduled payload")
    # Existing different content requires review and cannot overwrite it.
    restarted.tick(NOW + timedelta(hours=22))
    result = wait(restarted.transfers)
    assert result.changed == 1
    assert restarted.advance(result) == result
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert (dst / "new.txt").read_bytes() == b"independent writer wins"
    assert not (dst / "another.txt").exists()
    assert restarted.tick(NOW + timedelta(days=100)) is None


@pytest.mark.integration
@pytest.mark.parametrize("kind", [TransferKind.SYNC, TransferKind.MOVE])
def test_scheduled_destructive_jobs_only_preview_and_pause(configs, monkeypatch, kind):
    scheduler, service, schedule, src, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    profile = replace(schedule.profile, kind=kind)
    service.save(profile)
    schedule = replace(schedule, profile=profile)
    scheduler.save(schedule, NOW)
    (dst / "retain.txt").write_bytes(b"not authorized to delete")
    scheduler.tick(NOW + timedelta(hours=2))
    result = wait(service)
    assert result.state == TransferState.REVIEW
    scheduler.advance(result)
    assert (src / "new.txt").exists() and (dst / "retain.txt").exists()
    assert not (dst / "new.txt").exists()
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].state == OccurrenceState.REVIEW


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
        assert execution.additions_only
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
