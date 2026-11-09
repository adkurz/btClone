"""Real login source/protection matrix, exact data and retained-write rejection."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from test_mount_recovery_integration import fixture, idle

from btclone.application.login_mounts import LoginMounts
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountState


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_login_mounts_only_selected_bound_clean_profiles(
    configs, monkeypatch, mode, source
):
    config, mounts, profile, backend = fixture(configs, monkeypatch, mode, source)
    profile = replace(profile, automount=True)
    mounts.save(profile)
    mounts.save(
        replace(profile, profile_id=str(uuid4()), name="not selected", automount=False)
    )
    mounts.store.save(
        replace(
            profile,
            profile_id=str(uuid4()),
            config_id=str(uuid4()),
            name="another configuration",
        )
    )
    batch = LoginMounts(mounts)
    try:
        result = batch.run()
        assert result.configuration.state == ConfigState.READY
        assert len(result.observations) == 1 and result.observations[0].ready
        assert set(mounts.processes) == {profile.profile_id}
        payload = b"Login exact payload\x00\xff"
        target = Path(result.observations[0].target + "\\")
        (target / "login.bin").write_bytes(payload)
        idle(mounts, profile.profile_id)
        assert (backend / "login.bin").read_bytes() == payload
        assert (
            mounts.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
        with pytest.raises(OperationError):
            batch.run()
        mismatch = LoginMounts(mounts).run(str(uuid4()))
        assert mismatch.configuration.state == ConfigState.CHANGED
        assert not mismatch.observations and not mounts.active()
        # Retained intent is never silently replayed by the next login.
        assert mounts.start(profile.profile_id).ready
        mounts.stop(profile.profile_id, force=True)
        retained = mounts.store.previous(profile.profile_id)
        result = LoginMounts(mounts).run()
        assert len(result.observations) == 1
        assert result.observations[0].issue == Issue.MOUNT_RECOVERY
        assert (
            not mounts.active()
            and mounts.store.previous(profile.profile_id) == retained
        )
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_login_changed_default_missing_file_and_cancel_never_redirect(
    configs, monkeypatch, mode
):
    config, mounts, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.RCLONE_DEFAULT
    )
    mounts.save(replace(profile, automount=True))
    original = Path(config.repository.active().path)
    original_bytes = original.read_bytes()
    other = original.with_name("new-default.conf")
    other.write_bytes(original_bytes)
    monkeypatch.setenv("RCLONE_CONFIG", str(other))
    result = LoginMounts(mounts).run()
    assert result.configuration.state == ConfigState.CHANGED
    assert not result.observations and not mounts.active()
    assert config.repository.active().path == str(original)
    monkeypatch.setenv("RCLONE_CONFIG", str(original))
    original.unlink()
    assert LoginMounts(mounts).run().configuration.state == ConfigState.MISSING
    assert not original.exists()
    original.write_bytes(original_bytes)
    # Explicit Reload is needed after replacement; login cannot accept changed
    # bytes or retarget a binding merely because a same-named remote exists.
    assert config.reload().state == ConfigState.READY
    mounts.cancel.set()
    assert LoginMounts(mounts).run().observations == ()
    assert not mounts.active()
