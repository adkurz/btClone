"""Saved configuration outcomes survive disposable cleanup failures only."""

from pathlib import Path

import pytest
from conftest import config_service
from test_config_work import artifact, inventory
from test_crypt_remotes_integration import ready

from btclone.application import config_cleanup
from btclone.application.config_cleanup import cleanup_committed
from btclone.application.config_transactions import ConfigTransactions
from btclone.application.config_work import ConfigurationWorkFiles
from btclone.domain.config_work import WorkKind, WorkState
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import digest, observe, write_private
from btclone.infrastructure.config_work import release


@pytest.mark.parametrize(
    "fault", ["file", "directory", "receipt", "changed", "os-error", "release-os-error"]
)
def test_cleanup_warning_preserves_checks_and_releases_owner(
    workspace, monkeypatch, fault
):
    service = config_service(workspace)
    root = service.repository.directory
    path = artifact(service, WorkKind.TRANSACTION, active=True)
    expected = digest(path.read_bytes())
    original = config_cleanup.dispose_leaf

    def dispose(target, **kwargs):
        if fault == "os-error":
            raise PermissionError("fixture file access failure")
        if (fault == "file" and target == path) or (
            fault == "directory" and target == path.parent
        ):
            raise OperationError(Issue.CLEANUP)
        original(target, **kwargs)

    def fail_receipt(*args, **kwargs):
        raise OperationError(Issue.CONFIG_ACCESS)

    def fail_release(*args):
        release(*args)
        raise PermissionError("fixture receipt access failure")

    monkeypatch.setattr(config_cleanup, "dispose_leaf", dispose)
    if fault == "receipt":
        monkeypatch.setattr(
            "btclone.infrastructure.config_work.dispose_leaf", fail_receipt
        )
    if fault == "release-os-error":
        monkeypatch.setattr(config_cleanup, "release", fail_release)
    if fault == "changed":
        path.write_bytes(b"independently changed candidate")
    assert cleanup_committed(
        root, path, expected_sha256=expected, remove_directory=True
    )
    assert path.exists() == (fault in {"file", "changed", "os-error"})
    items = inventory(ConfigurationWorkFiles(service))
    assert all(item.state.value != "active" for item in items)
    if fault == "changed":
        assert path.read_bytes() == b"independently changed candidate"
    if fault == "file":
        (item,) = items
        assert item.removable
        ConfigurationWorkFiles(service).remove(item)
        assert not path.exists()
    if fault == "receipt":
        (item,) = items
        assert item.removable and Path(item.receipt).is_file()
        ConfigurationWorkFiles(service).remove(item)
        assert not Path(item.receipt).exists()


def test_successful_cleanup_has_no_warning(workspace):
    service = config_service(workspace)
    path = artifact(service, WorkKind.TRANSACTION, active=True)
    write_private(path.with_name(path.name + ".old123"), b"")
    assert not cleanup_committed(
        service.repository.directory,
        path,
        expected_sha256=digest(path.read_bytes()),
        remove_directory=True,
    )
    assert not path.parent.exists()
    assert inventory(ConfigurationWorkFiles(service)) == ()


def test_creation_seed_cleanup_preserves_other_runtime_files(workspace):
    service = config_service(workspace)
    path = artifact(service, WorkKind.SEED, active=True)
    placeholder = path.with_name(path.name + ".old123")
    unrelated = path.with_name("other.conf.old123")
    write_private(placeholder, b"")
    write_private(unrelated, b"")
    assert not cleanup_committed(service.repository.directory, path, rclone_seed=True)
    assert not path.exists() and not placeholder.exists()
    assert unrelated.is_file()


@pytest.mark.parametrize("release_fails", [False, True])
def test_cleanup_does_not_hide_programming_errors(
    workspace, monkeypatch, release_fails
):
    service = config_service(workspace)
    path = artifact(service, WorkKind.TRANSACTION, active=True)

    def broken(*args, **kwargs):
        raise RuntimeError("fixture programming error")

    def fail_release(*args):
        release(*args)
        raise OperationError(Issue.CLEANUP)

    monkeypatch.setattr(config_cleanup, "dispose_leaf", broken)
    if release_fails:
        monkeypatch.setattr(config_cleanup, "release", fail_release)
    with pytest.raises(RuntimeError):
        cleanup_committed(service.repository.directory, path)
    (item,) = inventory(ConfigurationWorkFiles(service))
    assert item.removable


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("operation", ["save", "remote", "export"])
def test_real_saved_result_survives_cleanup_across_sources_and_modes(
    configs, monkeypatch, mode, source, operation
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    tx = ConfigTransactions(service)
    before = service.verified_active()
    definitions = service.definitions(before)
    retained = []

    def fail_cleanup(path, **kwargs):
        retained.append(path)
        raise OperationError(Issue.CLEANUP)

    with monkeypatch.context() as patch:
        patch.setattr(config_cleanup, "dispose_leaf", fail_cleanup)
        if operation == "remote":
            result = remotes.begin("saved", "local", {})
            view = result.config_view
            assert {row.name for row in result.remotes} >= {"saved"}
        elif operation == "export":
            view = tx.export(root / "export.conf", mode)
            assert service.repository.active() == before
        else:
            view = tx.save()
    assert view.cleanup_failed and view.state == ConfigState.READY
    assert not view.is_preview
    assert view.binding.observation == observe(Path(view.binding.path))
    assert view.binding.observation.protection == mode
    if operation != "export":
        assert service.repository.active() == view.binding
        assert view.remote_rows == remotes.list()
    assert service.repository.pending() is None
    assert len(retained) == 1 and retained[0].is_file()
    saved = service.definitions(view.binding)
    if operation == "remote":
        assert saved.pop("saved") == {"type": "local"}
    assert saved == definitions
    manager = ConfigurationWorkFiles(service)
    item = next(item for item in inventory(manager) if item.path == str(retained[0]))
    assert item.history
    if operation == "save":
        # rclone touch replaces the candidate after preparation released its
        # original receipt. Preserve that identity mismatch for explicit review;
        # a saved outcome must not grant new deletion authority.
        assert item.state == WorkState.UNVERIFIED and item.can_remove
        with pytest.raises(OperationError):
            manager.remove(item)
        assert retained[0].is_file()
    else:
        assert item.removable
        manager.remove(item)
        assert not retained[0].exists()
    reloaded = service.reload(startup=True)
    assert reloaded.state == ConfigState.READY and not reloaded.cleanup_failed


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["write", "readback", "metadata"])
def test_precommit_failure_still_requires_recovery(configs, monkeypatch, fault):
    service, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    tx = ConfigTransactions(service)
    binding = service.verified_active()
    tx.backup()
    pending, definitions = tx.commit.prepare(
        binding, Path(binding.path), binding.observation.protection, None, "replace"
    )

    def fail(*args, **kwargs):
        raise OperationError(Issue.CONFIG_ACCESS)

    if fault == "write":
        monkeypatch.setattr("btclone.application.config_commit.commit_bytes", fail)
    elif fault == "readback":
        monkeypatch.setattr(service, "definitions", fail)
    else:
        monkeypatch.setattr(service.repository, "save", fail)
    monkeypatch.setattr(
        config_cleanup, "dispose_leaf", lambda *a, **k: pytest.fail("Early cleanup")
    )
    with pytest.raises(OperationError) as failure:
        tx.commit.commit(pending, definitions)
    assert failure.value.issue == Issue.CONFIG_ACCESS
    assert service.repository.pending() is not None
    assert Path(pending.candidate).is_file()
    release(service.repository.directory, Path(pending.candidate))


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_created_config_survives_seed_cleanup_failure(configs, monkeypatch, mode):
    service, root = configs

    def fail(*args, **kwargs):
        raise OperationError(Issue.CLEANUP)

    original = config_cleanup.dispose_leaf

    def dispose(path, **kwargs):
        if path.name.startswith("empty-"):
            fail()
        original(path, **kwargs)

    monkeypatch.setattr(config_cleanup, "dispose_leaf", dispose)
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend", lambda: pytest.fail("Keyring")
        )
    view = ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Disposable-creation-unlock!"
        if mode == ConfigProtectionMode.ENCRYPTED
        else None,
    )
    assert view.cleanup_failed and view.state == ConfigState.READY
    assert service.repository.active() == view.binding
    assert service.repository.pending() is None
    items = inventory(ConfigurationWorkFiles(service))
    (item,) = items
    assert item.kind == WorkKind.SEED and item.removable
    ConfigurationWorkFiles(service).remove(item)
