"""Real rclone: remote retargets revoke scheduled authority before file writes."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready, selected
from test_live_configuration import token
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState, Trigger
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.config_runtime import command


def setup(configs, monkeypatch, source, mode):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    src, approved, other = (root / name for name in ("src", "approved", "other"))
    for path in (src, approved / "active", other / "active"):
        path.mkdir(parents=True)
    (src / "payload.txt").write_bytes(b"approved payload")
    (other / "active" / "valuable.txt").write_bytes(b"must remain untouched")
    remotes.begin("disk", "local", {})
    remotes.begin("leaf", "alias", {"remote": f"disk:{approved}"})
    remotes.begin("target", "alias", {"remote": "leaf:"})
    binding = config.verified_active()
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            binding.config_id,
            "approved sync",
            Endpoint(str(src)),
            Endpoint("active", selected(remotes, "target").remote_id),
        ),
        kind=TransferKind.SYNC,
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
    return scheduler, service, remotes, config, src, approved, other


def retarget(remotes, config, other, change):
    if change == "manager":
        remotes.begin(
            "leaf", "alias", {"remote": f"disk:{other}"}, selected(remotes, "leaf")
        )
    else:
        command(
            config.context(config.verified_active()),
            ("config", "update", "leaf", "remote", f"disk:{other}"),
            config.cancel,
        )
        config.reload()


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("change", ["manager", "external"])
def test_nested_retarget_pauses_all_source_and_protection_modes(
    configs, monkeypatch, source, mode, change
):
    scheduler, service, remotes, config, src, approved, other = setup(
        configs, monkeypatch, source, mode
    )
    remote_id = selected(remotes, "target").remote_id
    retarget(remotes, config, other, change)
    assert selected(remotes, "target").remote_id == remote_id
    with pytest.raises(OperationError, match="schedule_changed"):
        scheduler.tick(NOW + timedelta(hours=2))
    saved = scheduler.store.schedules()[0]
    assert saved.state == ScheduleState.PAUSED and saved.issue == Issue.SCHEDULE_CHANGED
    assert not service.active() and not service.history()
    assert (other / "active" / "valuable.txt").read_bytes() == b"must remain untouched"
    assert not (other / "active" / "payload.txt").exists()
    assert not list((approved / "active").iterdir())
    assert (src / "payload.txt").read_bytes() == b"approved payload"
    assert scheduler.tick(NOW + timedelta(days=2)) is None


@pytest.mark.integration
@pytest.mark.parametrize("stage", ["restart", "review", "save"])
def test_changed_targets_never_bootstrap_or_reuse_preview_authority(
    configs, monkeypatch, stage
):
    scheduler, service, remotes, config, _, _, other = setup(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    if stage == "review":
        scheduler.tick(NOW + timedelta(hours=2))
        preview = wait(service)
        assert preview.state == TransferState.REVIEW
    retarget(remotes, config, other, "external")
    if stage == "restart":
        scheduler = Scheduler(TransferService(config))
    with pytest.raises(OperationError, match="schedule_changed"):
        if stage == "review":
            scheduler.advance(preview)
        elif stage == "save":
            scheduler.save(replace(scheduler.store.schedules()[0], interval_s=120), NOW)
        else:
            scheduler.tick(NOW + timedelta(hours=2))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert (other / "active" / "valuable.txt").read_bytes() == b"must remain untouched"
    assert not (other / "active" / "payload.txt").exists()


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_success_survives_retarget_before_schedule_completion(
    configs, monkeypatch, source, mode
):
    scheduler, service, remotes, config, src, approved, other = setup(
        configs, monkeypatch, source, mode
    )
    original = scheduler.store.schedules()[0]
    following_path = src.parent / "following"
    following = TransferProfile.new(
        original.profile.config_id,
        "independent follow-up",
        Endpoint(str(approved / "active")),
        Endpoint(str(following_path)),
    )
    service.save(following)
    scheduler.save(
        replace(
            original,
            profile=following,
            trigger=Trigger.SUCCESS,
            after_profile=original.schedule_id,
        ),
        NOW,
    )

    due = NOW + timedelta(hours=2)
    scheduler.tick(due)
    scheduler.advance(wait(service))
    completed = wait(service)
    assert completed.state == TransferState.SUCCEEDED and completed.exit_code == 0
    retarget(remotes, config, other, "external")

    observed = scheduler.advance(completed)
    assert observed == completed
    occurrence = scheduler.store.history()[0]
    assert (occurrence.state, occurrence.run_id, occurrence.issue) == (
        OccurrenceState.SUCCEEDED,
        completed.run_id,
        Issue.NONE,
    )
    saved = next(
        s for s in scheduler.store.schedules() if s.schedule_id == original.schedule_id
    )
    assert saved.state == ScheduleState.PAUSED and saved.issue == Issue.SCHEDULE_CHANGED
    assert saved.approval_revision == original.approval_revision
    assert service.history()[0] == completed

    preview = scheduler.tick(due, event=observed)
    assert preview is not None and preview.profile == following and preview.preview
    scheduler.advance(wait(service))
    assert scheduler.advance(wait(service)).state == TransferState.SUCCEEDED
    assert (following_path / "payload.txt").read_bytes() == b"approved payload"
    assert scheduler.tick(due + timedelta(days=1), event=completed) is None
    assert (other / "active" / "valuable.txt").read_bytes() == b"must remain untouched"
    assert not (other / "active" / "payload.txt").exists()


@pytest.mark.integration
def test_verified_renewals_survive_restart_but_new_grants_require_reapproval(
    configs, monkeypatch
):
    scheduler, service, remotes, config, _, approved, _ = setup(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    command(
        config.context(config.verified_active()),
        ("config", "update", "disk", "token", token()),
        config.cancel,
    )
    config.reload()
    # This deliberately changed the opaque grant, so approve it explicitly.
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, state=ScheduleState.DISABLED), NOW)
    scheduler.save(original, NOW)
    original_revision = scheduler.store.schedules()[0].approval_revision
    command(
        config.context(config.verified_active()),
        (
            "config",
            "update",
            "disk",
            "token",
            token(access_token="renewed-canary", expiry="2026-10-29T10:00:00Z"),
        ),
        config.cancel,
    )
    command_context = config.reload().binding
    command(
        config.context(command_context),
        ("config", "update", "unrelated", "unknown_field", "benign change"),
        config.cancel,
    )
    config.reload()
    scheduler.tick(NOW + timedelta(hours=2))
    scheduler.advance(wait(service))
    completed = wait(service)
    # Model an actual child's benign token save before its completion is advanced.
    # The scheduler must persist this proven revision while the claim is active.
    command(
        config.context(config.verified_active()),
        (
            "config",
            "update",
            "disk",
            "token",
            token(access_token="completed-renewal", expiry="2026-10-30T10:00:00Z"),
        ),
        config.cancel,
    )
    config.reload()
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    saved = scheduler.store.schedules()[0]
    assert saved.approval_revision != original_revision
    assert saved.approval_revision == config.verified_active().observation.sha256
    assert (approved / "active" / "payload.txt").read_bytes() == b"approved payload"
    stored = scheduler.store.path.read_bytes()
    assert b"grant-canary" not in stored and b"renewed-canary" not in stored
    scheduler = Scheduler(TransferService(config))
    assert scheduler.tick(NOW + timedelta(hours=2)) is None
    assert scheduler.tick(NOW + timedelta(hours=4))
    scheduler.advance(wait(scheduler.transfers))
    scheduler.advance(wait(scheduler.transfers))
    command(
        config.context(config.verified_active()),
        ("config", "update", "disk", "token", token(refresh_token="new-grant-canary")),
        config.cancel,
    )
    config.reload()
    with pytest.raises(OperationError, match="schedule_changed"):
        scheduler.tick(NOW + timedelta(hours=6))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    scheduler.save(
        replace(scheduler.store.schedules()[0], state=ScheduleState.ENABLED),
        NOW + timedelta(hours=6),
    )
    assert scheduler.tick(NOW + timedelta(hours=8))
    scheduler.advance(wait(scheduler.transfers))
    assert scheduler.advance(wait(scheduler.transfers)).state == TransferState.SUCCEEDED


@pytest.mark.integration
@pytest.mark.parametrize("role", ["source", "backup"])
def test_source_and_backup_alias_changes_also_revoke_authority(
    configs, monkeypatch, role
):
    scheduler, service, remotes, config, src, _, other = setup(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    profile = service.profiles()[0]
    if role == "source":
        remotes.begin("input", "alias", {"remote": str(src)})
        profile = replace(
            profile, source=Endpoint("", selected(remotes, "input").remote_id)
        )
    else:
        profile = replace(
            profile, backup=Endpoint("versions", profile.destination.remote_id)
        )
    service.save(profile)
    scheduler.save(replace(scheduler.store.schedules()[0], profile=profile), NOW)
    if role == "source":
        remotes.begin(
            "input", "alias", {"remote": str(other)}, selected(remotes, "input")
        )
    else:
        retarget(remotes, config, other, "manager")
    with pytest.raises(OperationError, match="schedule_changed"):
        scheduler.tick(NOW + timedelta(hours=2))
    assert not service.active() and not service.history()
    assert (other / "active" / "valuable.txt").exists()
    assert Path(config.repository.active().path).exists()
