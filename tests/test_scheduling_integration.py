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
        state=ScheduleState.ENABLED,
    )
    scheduler.save(schedule, NOW)
    return scheduler, service, schedule, src, dst, config


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_duplicate_is_validated_and_stays_disabled_after_restart(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, _, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    original = schedule.profile
    before = scheduler.store.schedules()[0]
    draft = replace(
        original,
        profile_id=str(uuid4()),
        name="Separate backup",
        destination=Endpoint(str(dst.parent / "another-target")),
    )
    cache = Endpoint(str(config.repository.directory / "mount-cache"))
    for invalid in (
        replace(draft, source=cache),
        replace(draft, profile_id=original.profile_id),
        replace(draft, config_id=str(uuid4())),
    ):
        with pytest.raises(OperationError):
            service.save_duplicate(original, invalid)
        assert service.profiles() == (original,)
        assert scheduler.store.schedules() == (before,)
    service.save_duplicate(original, draft)
    restarted = Scheduler(TransferService(config))
    assert set(restarted.transfers.profiles()) == {original, draft}
    assert set(restarted.store.schedules()) == {
        before,
        replace(schedule, profile=draft, state=ScheduleState.DISABLED),
    }
    assert not restarted.store.history() and not restarted.transfers.history()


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
    (dst / "new.txt").write_bytes(b"old destination content")
    started = scheduler.tick(NOW + timedelta(hours=20))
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
    assert restarted.store.schedules()[0].state == ScheduleState.ENABLED
    (src / "another.txt").write_bytes(b"second actual scheduled payload")
    (src / "new.txt").write_bytes(b"changed source payload")
    restarted.tick(NOW + timedelta(hours=22))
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
def test_legacy_preview_schedule_does_not_change_files(configs, monkeypatch, kind):
    scheduler, service, schedule, src, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    profile = replace(schedule.profile, kind=kind)
    service.save(profile)
    scheduler.save(replace(schedule, profile=profile), NOW)
    with scheduler.store.connect() as db:
        db.execute(
            "UPDATE schedules SET value=json_set(value, '$.automatic_run', json('false'))"
        )
    (dst / "extra.txt").write_bytes(b"retain without consent")
    (dst / "new.txt").write_bytes(b"retain existing content")
    restarted = Scheduler(service)
    assert restarted.tick(NOW + timedelta(hours=2)) is None
    assert not service.active() and not service.history()
    assert (src / "new.txt").read_bytes() == b"scheduled exact payload"
    assert (dst / "new.txt").read_bytes() == b"retain existing content"
    assert (dst / "extra.txt").exists()
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.store.schedules()[0].issue == Issue.SCHEDULE_PREVIEW_ONLY
    assert not restarted.store.history()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_scheduled_transfer_runs_with_independent_mount(configs, monkeypatch, mode):
    scheduler, service, schedule, _, dst, config = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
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
        started = scheduler.tick(NOW + timedelta(hours=2))
        assert not started.preview and started.profile == schedule.profile
        completed = wait(service)
        assert completed.state == TransferState.SUCCEEDED
        scheduler.advance(completed)
        assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
        assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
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
def test_automatic_dispatch_waits_until_ui_allows_new_work(configs, monkeypatch):
    scheduler, service, _, _, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    due = NOW + timedelta(hours=2)
    before = scheduler.store.schedules()
    assert scheduler.tick(due, dispatch=False) is None
    assert not service.active() and not list(dst.iterdir())
    assert scheduler.current is None and scheduler.store.history() == ()
    assert scheduler.store.schedules() == before
    started = scheduler.tick(due)
    assert started.state == TransferState.RUNNING and not started.preview
    completed = wait(service)
    assert scheduler.advance(completed, allow_launch=False) == completed
    assert (
        completed.state == TransferState.SUCCEEDED
        and completed.run_id == started.run_id
    )
    assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    assert scheduler.current is None and service.history() == (completed,)
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_profile_edit_pauses_schedule_until_reenabled(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, old_destination, config = configured(
        configs, monkeypatch, source, mode
    )
    original = scheduler.store.schedules()[0]
    service.save(schedule.profile)
    assert scheduler.store.schedules() == (original,)
    due = NOW + timedelta(hours=2)
    assert scheduler.tick(due)
    initial_run = wait(service)
    assert initial_run.state == TransferState.SUCCEEDED
    scheduler.advance(initial_run)
    history = scheduler.store.history()
    (src / "new.txt").write_bytes(b"profile edited after first run")

    new_destination = old_destination.with_name("new-scheduled-target")
    edited = replace(schedule.profile, destination=Endpoint(str(new_destination)))
    service.save(edited)
    paused = scheduler.store.schedules()[0]
    assert paused.state == ScheduleState.PAUSED
    assert paused.issue == Issue.SCHEDULE_PROFILE_CHANGED
    assert not paused.next_at
    assert scheduler.store.history() == history
    assert scheduler.tick(due + timedelta(hours=2)) is None
    assert not service.active() and not new_destination.exists()
    assert (old_destination / "new.txt").read_bytes() == b"scheduled exact payload"

    service = TransferService(config)
    scheduler = Scheduler(service)
    assert scheduler.store.schedules() == (paused,)
    assert scheduler.tick(due + timedelta(hours=2)) is None
    with pytest.raises(OperationError, match=Issue.SCHEDULE_PROFILE_CHANGED):
        scheduler.save(schedule, due)
    scheduler.save(replace(schedule, profile=edited), due)
    started = scheduler.tick(due + timedelta(hours=2))
    completed = wait(service)
    scheduler.advance(completed)
    assert started.profile == completed.profile == edited
    assert completed.state == TransferState.SUCCEEDED
    assert (new_destination / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert (old_destination / "new.txt").read_bytes() == b"scheduled exact payload"


@pytest.mark.integration
def test_profile_edit_fails_if_schedule_pause_cannot_be_saved(configs, monkeypatch):
    scheduler, service, schedule, *_ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    original = scheduler.store.schedules()
    edited = replace(schedule.profile, name="profile save must wait for pause")
    with scheduler.store.connect() as db:
        db.execute(
            "CREATE TRIGGER refuse_pause BEFORE UPDATE ON schedules "
            "BEGIN SELECT RAISE(ABORT, 'injected pause failure'); END"
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        service.save(edited)
    assert service.profile(edited.profile_id) == schedule.profile
    assert scheduler.store.schedules() == original
    with scheduler.store.connect() as db:
        db.execute("DROP TRIGGER refuse_pause")
    service.save(edited)
    assert service.profile(edited.profile_id) == edited
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_schedule_reactivation_after_reselecting_same_file(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    path = Path(schedule.path)
    original = path.read_bytes()
    target = ConfigSourceMode.EXPLICIT_PATH
    if source == target:
        target = ConfigSourceMode.RCLONE_DEFAULT
        monkeypatch.setenv("RCLONE_CONFIG", str(path))
        assert config.discover(path.parent) == path
    active = config.accept(config.inspect(path, target).binding).binding
    assert active.config_id == schedule.profile.config_id
    due = NOW + timedelta(hours=2)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        scheduler.tick(due)
    assert not service.active() and not list(dst.iterdir())
    paused = scheduler.store.schedules()[0]
    assert paused.state == ScheduleState.PAUSED and paused.source == source
    history = scheduler.store.history()
    assert history[0].issue == Issue.CONFIG_CONFLICT
    draft = paused.activation_draft(active)
    assert draft is not None and draft.matches_binding(active)
    assert scheduler.store.schedules() == (paused,)
    scheduler.save(replace(draft, state=ScheduleState.ENABLED), due)
    restarted = Scheduler(service)
    assert restarted.store.history() == history
    assert restarted.store.schedules()[0].matches_binding(active)
    assert restarted.tick(due) is None
    assert restarted.tick(due + timedelta(hours=1))
    completed = wait(service)
    restarted.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert path.read_bytes() == original


@pytest.mark.integration
def test_pauses_for_missing_source(configs, monkeypatch):
    scheduler, service, schedule, *_ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    Path(schedule.path).rename(Path(schedule.path).with_suffix(".retained"))
    with pytest.raises(OperationError, match=Issue.CONFIG_MISSING):
        scheduler.tick(NOW + timedelta(hours=4))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].issue == Issue.CONFIG_MISSING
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
    (dst / "retain.txt").write_bytes(b"deletion limit still applies")
    started = scheduler.tick(NOW + timedelta(hours=2))
    assert started.state == TransferState.RUNNING and not started.preview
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
        execution = scheduler.tick(NOW + timedelta(hours=2))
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
    with pytest.raises(OperationError, match=Issue.CONFIG_LOCKED):
        scheduler.tick(NOW + timedelta(hours=4))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert (
        config.repository.active().observation.protection
        == ConfigProtectionMode.ENCRYPTED
    )
    assert Path(schedule.path).read_bytes() == original
    assert not service.active()


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_login_sync_waits_until_next_sign_in(configs, monkeypatch, source, mode):
    _, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    scheduler = Scheduler(service, login_key="session-one")
    profile = replace(schedule.profile, kind=TransferKind.SYNC)
    service.save(profile)
    extra = dst / "extra.txt"
    extra.write_bytes(b"retain until next login")
    scheduler.save(replace(schedule, profile=profile, trigger=Trigger.LOGIN), NOW)
    later = NOW + timedelta(hours=6)
    assert scheduler.tick(later) is None
    restarted = Scheduler(TransferService(config), login_key="session-one")
    assert restarted.tick(later) is None
    assert restarted.store.history() == ()
    assert extra.read_bytes() == b"retain until next login"
    assert not (dst / "new.txt").exists()

    next_login = Scheduler(TransferService(config), login_key="session-two")
    assert next_login.tick(later)
    completed = wait(next_login.transfers)
    next_login.advance(completed)
    assert completed.state == TransferState.SUCCEEDED and not completed.preview
    assert not extra.exists()
    assert (dst / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert next_login.tick(later) is None
    assert len(next_login.store.history()) == 1


@pytest.mark.integration
def test_windows_logon_identity_stable_and_not_a_credential():
    import threading

    from btclone.infrastructure.logon import logon_identity
    from btclone.infrastructure.windows_boot import boot_identity

    identity = logon_identity()
    assert logon_identity() == identity
    boot, luid = identity.rsplit(":", 1)
    assert boot == boot_identity(threading.Event())
    assert luid.isdigit()


@pytest.mark.integration
def test_restart_before_recording_completion_never_replays(configs, monkeypatch):
    scheduler, service, _, _, dst, config = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    started = scheduler.tick(NOW + timedelta(hours=2))
    assert started.state == TransferState.RUNNING and not started.preview
    assert wait(service).state == TransferState.SUCCEEDED
    # Simulate restart after rclone exited, before advancing intent.
    (dst / "new.txt").write_bytes(b"changed after transfer")
    restarted = Scheduler(TransferService(config))
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.store.history()[0].state == OccurrenceState.INTERRUPTED
    assert restarted.tick(NOW + timedelta(days=10)) is None
    assert (dst / "new.txt").read_bytes() == b"changed after transfer"


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_deleted_profile_removes_schedule_without_touching_files_or_history(
    configs, monkeypatch, mode
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    scheduler.tick(NOW + timedelta(hours=2))
    completed = wait(service)
    assert completed.state == TransferState.SUCCEEDED and not completed.preview
    assert scheduler.advance(completed) == completed
    history = scheduler.store.history()
    before = Path(schedule.path).read_bytes()
    assert history[0].state == OccurrenceState.SUCCEEDED
    assert history[0].run_id == completed.run_id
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
