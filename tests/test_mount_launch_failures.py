"""Preflight rejection and launch uncertainty must never kill or replay writes."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_mount_boundaries import profile

from btclone.application.mounts import MountService
from btclone.domain.configuration import ConfigSourceMode
from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.domain.mounts import MountState, VfsSettings
from btclone.domain.remotes import Provider
from btclone.infrastructure.config_files import write_private


def arranged(configs, monkeypatch):
    configurations, root = configs
    source = root / "source.conf"
    write_private(source, b"[disk]\ntype = local\n")
    binding = configurations.inspect(
        source, ConfigSourceMode.EXPLICIT_PATH, root
    ).binding
    item = profile(config_id=binding.config_id, target=str(root / "mount"))
    remote = SimpleNamespace(remote_id=item.remote_id, name="disk")
    service = MountService(configurations)
    # This unit harness isolates launch outcomes. Executable revalidation has
    # dedicated negative tests and real integration coverage.
    monkeypatch.setattr(service, "revalidate_executable", lambda: None)
    # This harness simulates an allowed folder mount. RedirectionGuard rejection
    # is exercised separately, before any process or durable launch intent.
    monkeypatch.setattr(
        "btclone.infrastructure.mount_targets.folder_mounts_blocked", lambda: False
    )
    service.store.save(item)
    monkeypatch.setattr(service.remotes, "snapshot", lambda: (binding, {}, (remote,)))
    monkeypatch.setattr(service.remotes, "registry", lambda binding: ())
    graph = MagicMock()
    graph.lineage.return_value = ()
    monkeypatch.setattr(
        "btclone.application.mounts.RemoteGraph.build", lambda *args: graph
    )
    return service, item, binding


@pytest.mark.parametrize(
    "failure",
    [
        "limit",
        "missing_winfsp",
        "config",
        "remote",
        "remote_name",
        "polling",
        "changed",
        "cancelled",
    ],
)
def test_preflight_blocks_before_process_creation(unit_configs, monkeypatch, failure):
    service, item, binding = arranged(unit_configs, monkeypatch)
    factory = MagicMock()
    monkeypatch.setattr("btclone.application.mounts.MountProcess", factory)
    if failure == "limit":
        service.processes.update({str(i): MagicMock() for i in range(8)})
    elif failure == "missing_winfsp":
        monkeypatch.setattr(
            "btclone.application.mounts.WindowsDependencies.winfsp",
            lambda self: Assessment(State.MISSING),
        )
    elif failure == "config":
        monkeypatch.setattr(
            service.remotes,
            "snapshot",
            lambda: (replace(binding, config_id=profile().config_id), {}, ()),
        )
    elif failure == "remote":
        monkeypatch.setattr(service.remotes, "snapshot", lambda: (binding, {}, ()))
    elif failure == "remote_name":
        remote = SimpleNamespace(remote_id=item.remote_id, name="--log-file=untrusted")
        monkeypatch.setattr(
            service.remotes, "snapshot", lambda: (binding, {}, (remote,))
        )
    elif failure == "polling":
        service.store.save(replace(item, vfs=VfsSettings(poll_s=60)))
        rc = MagicMock()
        rc.running.return_value.__enter__.return_value.call.return_value = {
            "Features": {"ChangeNotify": False}
        }
        monkeypatch.setattr(service.remotes, "controller", lambda binding: rc)
    elif failure == "changed":
        monkeypatch.setattr(
            "btclone.application.mounts.observe",
            lambda path: replace(binding.observation, sha256="changed"),
        )
    elif failure == "cancelled":
        service.cancel.set()
    with pytest.raises(OperationError):
        service.start(item.profile_id, reset_cancel=failure != "cancelled")
    factory.assert_not_called()
    assert service.store.uncertain() == ()


@pytest.mark.parametrize(
    "failure",
    [
        "launch_error",
        "live_error",
        "early_exit",
        "timeout",
        "cancel",
        "changed_before_launch",
    ],
)
@pytest.mark.parametrize("automatic", [False, True])
def test_partial_launch_owns_uncertainty_and_never_silently_retries(
    unit_configs, monkeypatch, failure, automatic
):
    service, item, binding = arranged(unit_configs, monkeypatch)
    service.store.set_automatic_recovery(item.profile_id, automatic)
    child = MagicMock()
    child.process = (
        None
        if failure in {"launch_error", "changed_before_launch"}
        else SimpleNamespace(pid=123)
    )
    child.alive.return_value = failure in {"live_error", "timeout", "cancel"}
    child.target = item.target
    child.context = service.configurations.context(binding)
    child.suppressed = 0
    child.rc_verified = False
    child.filesystem_ready.return_value = False
    child.drain_issue = Issue.NONE
    if failure in {"launch_error", "live_error"}:
        child.start.side_effect = OSError("private")
    elif failure == "cancel":
        child.start.side_effect = lambda cancel: cancel.set()
    if failure == "timeout":
        times = iter([0, 100])
        monkeypatch.setattr(
            "btclone.application.mounts.time.monotonic", lambda: next(times)
        )
    if failure == "changed_before_launch":
        observed = iter(
            [binding.observation, replace(binding.observation, sha256="changed")]
        )
        monkeypatch.setattr(
            "btclone.application.mounts.observe", lambda path: next(observed)
        )
    monkeypatch.setattr("btclone.application.mounts.MountProcess", lambda *args: child)
    if failure in {"launch_error", "live_error", "changed_before_launch"}:
        with pytest.raises((OSError, OperationError)):
            service.start(item.profile_id)
    else:
        result = service.start(item.profile_id)
        assert result.state in {
            MountState.FAILED,
            MountState.DEGRADED,
            MountState.BLOCKED,
        }
    if failure in {"launch_error", "changed_before_launch"}:
        assert not service.active() and not service.store.uncertain()
    else:
        assert service.store.uncertain() == (item.profile_id,)
    if failure in {"live_error", "timeout", "cancel"}:
        assert service.active()
        child.dispose.assert_not_called()
        service.reservations.pop(item.profile_id).close()
    if failure == "cancel":
        assert service.profile(item.profile_id).automatic_recovery == automatic
        assert not service.supervisor.pending()
        assert not service.supervisor.store.read(item.profile_id).automatic
    if failure == "early_exit":
        # Popen really launched in this run; a fast child exit is recoverable,
        # unlike merely toggling a retained profile after manager restart.
        assert service.supervisor.pending() == automatic
        assert service.supervisor.store.read(item.profile_id).attempts == 0


def test_config_writes_require_quiescence_and_profile_reference_blocks_delete(
    unit_configs, monkeypatch
):
    from btclone.application.remote_basics import basic

    service, item, binding = arranged(unit_configs, monkeypatch)
    service.processes[item.profile_id] = MagicMock()
    with pytest.raises(OperationError, match="mount_busy"):
        service.configurations.require_quiescent()
    service.processes.clear()
    monkeypatch.setattr(service.configurations, "verified_active", lambda: binding)
    with pytest.raises(OperationError, match="mount_busy"):
        basic(
            service.remotes,
            "delete",
            SimpleNamespace(config_id=item.config_id, remote_id=item.remote_id),
        )


@pytest.mark.parametrize(
    "trust", [{}, {"known_hosts_file": "none"}, {"pin_host_key": "true"}]
)
def test_sftp_host_policy_reaches_mount_preflight(unit_configs, monkeypatch, trust):
    service, item, binding = arranged(unit_configs, monkeypatch)
    definitions = {"disk": {"type": "sftp", "host": "example.invalid", **trust}}
    remote = SimpleNamespace(remote_id=item.remote_id, name="disk")
    monkeypatch.setattr(
        service.remotes, "snapshot", lambda: (binding, definitions, (remote,))
    )
    monkeypatch.setattr(
        service.remotes, "registry", lambda binding: (SimpleNamespace(name="sftp"),)
    )
    graph = MagicMock()
    graph.lineage.return_value = ("disk",)
    monkeypatch.setattr(
        "btclone.application.mounts.RemoteGraph.build", lambda *args: graph
    )
    prepared = service._prepare_start(item.profile_id, reset_cancel=True, recover=False)
    assert prepared.definitions == definitions
    assert prepared.lineage == ("disk",)


def test_polling_capability_comes_from_selected_backend(unit_configs, monkeypatch):
    service, item, binding = arranged(unit_configs, monkeypatch)
    service.store.save(replace(item, vfs=VfsSettings(poll_s=60)))
    rc = MagicMock()
    rc.running.return_value.__enter__.return_value.call.return_value = {
        "Features": {"ChangeNotify": True}
    }
    monkeypatch.setattr(service.remotes, "controller", lambda binding: rc)
    child = MagicMock()
    child.process = None
    child.alive.return_value = False
    child.filesystem_ready.return_value = False
    child.start.side_effect = OSError("stop test before starting process")
    monkeypatch.setattr("btclone.application.mounts.MountProcess", lambda *args: child)
    with pytest.raises(OSError):
        service.start(item.profile_id)
    rc.running.return_value.__enter__.return_value.call.assert_called_once_with(
        "operations/fsinfo", {"fs": "disk:"}
    )


def test_webdav_mount_checks_command_before_polling_or_launch(
    unit_configs, monkeypatch
):
    service, item, binding = arranged(unit_configs, monkeypatch)
    service.store.save(replace(item, vfs=VfsSettings(poll_s=60)))
    definitions = {
        "disk": {"type": "alias", "remote": "dav:"},
        "dav": {
            "type": "webdav",
            "url": "https://example.invalid/",
            "bearer_token_command": "local command",
        },
    }
    rows = service.remotes.identities.refresh(
        binding.config_id, binding.observation.sha256, definitions
    )
    # Give the existing profile the alias's stable identity.
    alias = next(remote for remote in rows if remote.name == "disk")
    service.store.save(
        replace(service.profile(item.profile_id), remote_id=alias.remote_id)
    )
    monkeypatch.setattr(
        service.remotes, "snapshot", lambda: (binding, definitions, rows)
    )
    monkeypatch.setattr(
        service.remotes,
        "registry",
        lambda _: (
            Provider("alias", "", (), virtual=True),
            Provider("webdav", "", (), virtual=False),
        ),
    )
    graph = MagicMock()
    graph.lineage.return_value = ("disk", "dav")
    monkeypatch.setattr(
        "btclone.application.mounts.RemoteGraph.build", lambda *args: graph
    )
    controller = MagicMock()
    factory = MagicMock()
    monkeypatch.setattr(service.remotes, "controller", controller)
    monkeypatch.setattr("btclone.application.mounts.MountProcess", factory)
    with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
        service.start(item.profile_id)
    controller.assert_not_called()
    factory.assert_not_called()
