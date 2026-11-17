"""Real rclone readback refreshes token changes without restarting owned mounts."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from test_mount_recovery_integration import fixture as mount_fixture
from test_mount_recovery_integration import idle

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue
from btclone.domain.mounts import MountState
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_files import ENCRYPTED_HEADER, observe
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.mount_activity import MountActivity
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.infrastructure.paths import prepare_private_directory


def fixture(configs, monkeypatch, mode, source, *, delay=0):
    # Token-only refresh must preserve source permissions. Ordinary metadata no
    # longer makes its entire parent private; rclone replacements inherit from
    # this explicitly private fixture directory instead. Keep the privacy guard.
    config, root = configs
    sensitive = root / "mount-fixture"
    prepare_private_directory(sensitive)
    return mount_fixture((config, sensitive), monkeypatch, mode, source, delay=delay)


def token(access="first-canary", grant="stable-grant-canary"):
    return json.dumps(
        {
            "access_token": access,
            "refresh_token": grant,
            "expiry": "2026-10-21T00:00:00Z",
            "token_type": "Bearer",
        }
    )


def update(config, **fields):
    binding = config.repository.active()
    arguments = (
        "config",
        "update",
        "disk",
        *(s for pair in fields.items() for s in pair),
    )
    command(config.context(binding), arguments, config.cancel)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_config_edits_preserve_mount_writes_and_recovery(
    configs, monkeypatch, mode, source
):
    config, service, profile, backend = fixture(
        configs, monkeypatch, mode, source, delay=1
    )
    update(config, token=token())
    config.reload()
    service.supervisor.enable(profile.profile_id)
    logger = activity_logger(config.repository.directory)
    activity = MountActivity(OperationActivity(logger))
    try:
        initial = service.supervisor.retry(profile.profile_id, recover=False)
        assert initial.ready and initial.automatic
        process = service.processes[profile.profile_id]
        context, pid, cache = process.context, initial.pid, process.cache
        (Path(process.target + "\\") / "retained.txt").write_bytes(
            b"exact refresh payload"
        )
        assert not activity.observe((initial,)).events
        update(config, token=token("renewed-canary"))
        before_refresh = config.repository.active()
        policy = service.supervisor.store.read(profile.profile_id)
        service.supervisor.store.write(profile.profile_id, replace(policy, attempts=3))
        observed = service.supervisor.inspect(profile.profile_id)
        assert observed.state == MountState.MOUNTED and observed.issue == Issue.NONE, (
            observed.issue
        )
        assert observed.pid == pid and observed.automatic
        assert observed.retry_attempts == 3
        assert process.context is context and process.cache == cache
        assert (
            service.supervisor.authorized[profile.profile_id].binding
            == config.repository.active()
        )
        assert config.repository.active().observation != before_refresh.observation
        view = service.take_configuration_view()
        assert view and view.remote_rows and view.binding == config.repository.active()
        assert not activity.observe((observed,)).events
        # Explicit reactivation must use the last validated binding, while the
        # immutable process launch context still records its original revision.
        service.supervisor.disable(profile.profile_id)
        service.supervisor.enable(profile.profile_id)
        assert (
            service.supervisor.authorized[profile.profile_id].binding
            == config.repository.active()
        )
        # No repeated reload/controller or metadata churn for an unchanged file.
        service.supervisor.inspect(profile.profile_id)
        assert service.take_configuration_view() is None
        idle(service, profile.profile_id)
        assert (backend / "retained.txt").read_bytes() == b"exact refresh payload"
        attempts = service.supervisor.store.read(profile.profile_id).attempts
        update(config, description="changed mounted options")
        updated = service.supervisor.inspect(profile.profile_id)
        assert updated.state == MountState.MOUNTED and updated.issue == Issue.NONE
        assert updated.pid == pid and updated.automatic
        assert updated.retry_attempts == attempts
        assert service.store.previous(profile.profile_id) is not None and cache.is_dir()
        assert process.alive() and process.context is context
        updated_view = service.take_configuration_view()
        assert updated_view is not None and updated_view.state == ConfigState.READY
        assert (
            service.supervisor.authorized[profile.profile_id].binding
            == updated_view.binding
            == config.repository.active()
        )
        assert config.definitions(updated_view.binding)["disk"]["description"] == (
            "changed mounted options"
        )
        idle(service, profile.profile_id)
        assert (
            service.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
    finally:
        if service.active():
            service.stop(profile.profile_id, force=True)
        for handler in logger.handlers:
            handler.close()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_large_unrelated_config_edit_preserves_live_mount_recovery(
    configs, monkeypatch, mode, source
):
    config, service, profile, _ = fixture(configs, monkeypatch, mode, source)
    identity = profile.profile_id
    service.supervisor.enable(identity)
    try:
        initial = service.supervisor.retry(identity, recover=False)
        assert initial.ready and initial.automatic
        binding = config.repository.active()
        # Write independently of the manager through rclone, preserving the
        # source's protection. The JSON dump exceeds the small VFS response cap.
        with ConfigController(
            config.context(binding),
            config.repository.directory / "config-runtime",
            config.cancel,
        ).running() as controller:
            controller.call(
                "config/create",
                {
                    "name": "unrelated-large",
                    "type": "local",
                    "parameters": {"description": "x" * (1024 * 1024)},
                    "opt": {"nonInteractive": True, "noOutput": True},
                },
            )
        path = Path(binding.path)
        updated = observe(path)
        assert updated != binding.observation and updated.protection == mode
        assert config.repository.active() == binding

        observed = service.supervisor.inspect(identity)
        assert observed.state == MountState.MOUNTED and observed.issue == Issue.NONE
        assert observed.pid == initial.pid and observed.ready and observed.automatic
        view = service.take_configuration_view()
        assert view is not None and view.state == ConfigState.READY
        assert view.binding == replace(binding, observation=updated)
        assert service.supervisor.authorized[identity].binding == view.binding
        assert observe(path) == updated
        assert service.stop(identity, writers_closed=True).state == MountState.STOPPED
    finally:
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_new_mount_uses_live_binding_without_touching_file(configs, monkeypatch, mode):
    config, service, profile, _ = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH
    )
    saved = config.repository.active()
    update(config, description="fresh settings before mounting")
    path = Path(saved.path)
    current = observe(path)
    assert current != saved.observation and config.repository.active() == saved
    expected = path.read_bytes()
    try:
        result = service.start(profile.profile_id)
        assert result.ready and result.issue == Issue.NONE
        process = service.processes[profile.profile_id]
        assert process.context.binding == replace(saved, observation=current)
        assert path.read_bytes() == expected
        assert (
            service.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
    finally:
        if service.active():
            service.stop(profile.profile_id, force=True)


@pytest.mark.integration
def test_restoring_readable_config_recovers_view_without_regranting_authority(
    configs, monkeypatch
):
    config, service, profile, _ = fixture(
        configs,
        monkeypatch,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
    )
    update(config, token=token())
    config.reload()
    binding = config.repository.active()
    path = Path(binding.path)
    original = path.read_bytes()
    assert b"stable-grant-canary" in original
    service.supervisor.enable(profile.profile_id)
    try:
        initial = service.supervisor.retry(profile.profile_id, recover=False)
        assert initial.ready and initial.automatic
        process = service.processes[profile.profile_id]
        # The live process can still answer RC while the on-disk file is locked.
        path.write_bytes(ENCRYPTED_HEADER + b"\n")
        failed = service.supervisor.inspect(profile.profile_id)
        assert failed.issue == Issue.CONFIG_LOCKED and not failed.automatic
        assert service.take_configuration_view().state == ConfigState.LOCKED
        path.write_bytes(original)
        assert observe(path) == binding.observation
        restored = service.supervisor.inspect(profile.profile_id)
        assert restored.ready and restored.issue == Issue.NONE
        assert restored.pid == initial.pid and not restored.automatic
        assert service.processes[profile.profile_id] is process
        assert service.take_configuration_view().state == ConfigState.READY
        assert profile.profile_id not in service.supervisor.authorized
        idle(service, profile.profile_id)
        assert (
            service.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
    finally:
        if service.active():
            service.stop(profile.profile_id, force=True)
