"""Source readback cannot outlive its worker, binding or launch authority."""

import copy
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from btclone.application import config_source_snapshot as snapshots
from btclone.application.config_commit import ConfigCommit
from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    LaunchContext,
    Observation,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import digest


@pytest.fixture
def source(monkeypatch, tmp_path):
    data = b"[existing]\ntype = local\nunknown = private-fixture-value\n"
    path = str(tmp_path / "source.conf")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(tmp_path),
        Observation(
            path,
            path,
            digest(data),
            "identity",
            ConfigProtectionMode.PLAINTEXT,
            True,
            True,
        ),
    )
    context = LaunchContext(
        str(tmp_path / "rclone.exe"), "a" * 64, binding, str(tmp_path)
    )
    service = Mock(spec=ConfigBindingService)
    service.cancel = threading.Event()
    service.repository = SimpleNamespace(active=Mock(return_value=binding))
    service.secrets = Mock()
    service.verified_active.return_value = binding
    service.context.return_value = context
    service.definitions.return_value = {
        "existing": {"type": "local", "unknown": "private-fixture-value"}
    }

    def check(value):
        if service.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    service.service_check_binding.side_effect = check
    environment = {"SystemRoot": "C:/Windows"}
    observed = Mock(return_value=binding.observation)

    @contextmanager
    def verified(context, cancel):
        assert context == service.context.return_value
        yield Path(context.executable)

    monkeypatch.setattr(snapshots, "observe", observed)
    monkeypatch.setattr(snapshots, "verified_executable", verified)
    monkeypatch.setattr(
        snapshots, "operation_environment", lambda context: dict(environment)
    )
    return service, binding, data, environment, observed


def test_one_read_independent_definitions_and_shared_expiry(source):
    service, binding, data, _, _ = source
    with snapshots.source_snapshot(service, binding) as snapshot:
        copied = copy.copy(snapshot)
        first = snapshot.definitions()
        first["existing"]["unknown"] = "changed locally"
        second = snapshot.reuse(service, binding)
        assert second["existing"]["unknown"] == "private-fixture-value"
        snapshot.verify_copy(service, binding, data)
        assert "private-fixture-value" not in repr(snapshot)
        service.definitions.assert_called_once_with(binding)
        service.secrets.retrieve.assert_not_called()
    assert second["existing"]["unknown"] == "private-fixture-value"
    assert not snapshot._definitions
    for retained in (snapshot, copied):
        with pytest.raises(OperationError) as error:
            retained.reuse(service, binding)
        assert error.value.issue == Issue.CONFIG_CONFLICT


@pytest.mark.parametrize(
    "fault", ["expected", "readback", "context", "environment", "cancel"]
)
def test_capture_rejects_authority_changes_and_clears_on_error(source, fault):
    service, binding, _, environment, observed = source
    definitions = service.definitions.return_value
    if fault == "expected":
        service.verified_active.return_value = replace(
            binding, cwd=str(Path(binding.cwd) / "other")
        )
    else:

        def read(value):
            if fault == "readback":
                observed.return_value = replace(
                    binding.observation, identity="replacement"
                )
            elif fault == "context":
                service.context.return_value = replace(
                    service.context.return_value, executable_hash="b" * 64
                )
            elif fault == "environment":
                environment["SystemRoot"] = "C:/Other"
            else:
                service.cancel.set()
            return definitions

        service.definitions.side_effect = read
    with (
        pytest.raises(OperationError) as error,
        snapshots.source_snapshot(service, binding),
    ):
        pytest.fail("Changed authority must not be yielded")
    assert error.value.issue == (
        Issue.CANCELLED if fault == "cancel" else Issue.CONFIG_CONFLICT
    )
    if fault != "expected":
        assert not definitions


@pytest.mark.parametrize(
    "fault", ["service", "source", "active", "path", "hash", "environment", "cancel"]
)
def test_reuse_rejects_context_changes_before_a_second_read(source, monkeypatch, fault):
    service, binding, _, environment, _ = source
    with snapshots.source_snapshot(service, binding) as snapshot:
        target, selected = service, binding
        if fault == "service":
            target = Mock(spec=ConfigBindingService)
        elif fault == "source":
            selected = replace(binding, cwd=str(Path(binding.cwd) / "other"))
        elif fault == "active":
            service.repository.active.return_value = None
        elif fault == "path":
            service.context.return_value = replace(
                snapshot.context, executable="C:/other.exe"
            )
        elif fault == "hash":
            service.context.return_value = replace(
                snapshot.context, executable_hash="b" * 64
            )
        elif fault == "environment":
            environment["SystemRoot"] = "C:/Other"
        else:
            service.cancel.set()
        with pytest.raises(OperationError) as error:
            snapshot.reuse(target, selected)
        assert error.value.issue == (
            Issue.CANCELLED if fault == "cancel" else Issue.CONFIG_CONFLICT
        )
        service.definitions.assert_called_once()


def test_live_selection_and_credential_loss_are_not_cached(source):
    service, binding, _, _, observed = source
    reference = CredentialReference.new(binding.config_id, "btClone-test-snapshot")
    encrypted = replace(
        binding,
        observation=replace(
            binding.observation, protection=ConfigProtectionMode.ENCRYPTED
        ),
        credential=reference,
    )
    service.verified_active.return_value = encrypted
    service.repository.active.return_value = encrypted
    service.context.return_value = replace(
        service.context.return_value, binding=encrypted
    )
    observed.return_value = encrypted.observation
    with snapshots.source_snapshot(service, encrypted) as snapshot:
        snapshot.reuse(service, encrypted)
        service.secrets.retrieve.assert_called_once_with(reference)
        service.secrets.retrieve.side_effect = OperationError(Issue.CONFIG_LOCKED)
        with pytest.raises(OperationError) as error:
            snapshot.reuse(service, encrypted)
        assert error.value.issue == Issue.CONFIG_LOCKED
        service.secrets.retrieve.side_effect = None
        service.repository.active.return_value = binding
        with pytest.raises(OperationError) as error:
            snapshot.reuse(service, encrypted)
        assert error.value.issue == Issue.CONFIG_CONFLICT


def test_location_input_change_is_not_hidden_by_frozen_launch_environment(
    source, monkeypatch
):
    service, binding, _, _, _ = source
    bound = replace(binding, location_context=(("HOME", "C:/Approved"),))
    service.verified_active.return_value = bound
    service.repository.active.return_value = bound
    service.context.return_value = replace(service.context.return_value, binding=bound)
    current = Mock(return_value=bound.location_context)
    monkeypatch.setattr(snapshots, "location_context", current)
    with snapshots.source_snapshot(service, bound) as snapshot:
        snapshot.reuse(service, bound)
        current.return_value = (("HOME", ""),)
        with pytest.raises(OperationError) as error:
            snapshot.reuse(service, bound)
        assert error.value.issue == Issue.CONFIG_CONFLICT


def test_encrypted_snapshot_without_a_credential_cannot_authorize_reuse(source):
    service, binding, _, _, observed = source
    encrypted = replace(
        binding,
        observation=replace(
            binding.observation, protection=ConfigProtectionMode.ENCRYPTED
        ),
    )
    service.verified_active.return_value = encrypted
    service.repository.active.return_value = encrypted
    service.context.return_value = replace(
        service.context.return_value, binding=encrypted
    )
    observed.return_value = encrypted.observation
    # Only this injected read can produce such a snapshot. Real definitions()
    # already rejects the absent credential before launching its first process.
    with snapshots.source_snapshot(service, encrypted) as snapshot:
        with pytest.raises(OperationError) as error:
            snapshot.reuse(service, encrypted)
        assert error.value.issue == Issue.CONFIG_LOCKED
        service.secrets.retrieve.assert_not_called()


@pytest.mark.parametrize("fault", ["file", "executable", "pending"])
def test_reuse_keeps_live_file_executable_and_pending_checks(
    source, monkeypatch, fault
):
    service, binding, _, _, observed = source
    with snapshots.source_snapshot(service, binding) as snapshot:
        if fault == "file":
            observed.return_value = replace(binding.observation, identity="replacement")
            issue = Issue.CONFIG_CONFLICT
        elif fault == "pending":
            issue = Issue.CONFIG_RECOVERY
            service.require_idle.side_effect = OperationError(issue)
        else:
            issue = Issue.CHANGED

            @contextmanager
            def changed(context, cancel):
                raise OperationError(issue)
                yield  # The injected verification failure never grants a lease.

            monkeypatch.setattr(snapshots, "verified_executable", changed)
        with pytest.raises(OperationError) as error:
            snapshot.reuse(service, binding)
        assert error.value.issue == issue
        service.definitions.assert_called_once()


@pytest.mark.parametrize(
    "fault", ["bytes", "identity", "target", "protection", "writable", "cancel"]
)
def test_copy_rechecks_exact_bytes_and_complete_observation(source, fault):
    service, binding, data, _, observed = source
    with snapshots.source_snapshot(service, binding) as snapshot:
        if fault == "bytes":
            data += b"\n# copy race\n"
        elif fault == "cancel":
            service.cancel.set()
        else:
            values = {
                "identity": "replacement",
                "target": "C:/elsewhere.conf",
                "protection": ConfigProtectionMode.ENCRYPTED,
                "writable": False,
            }
            observed.return_value = replace(
                binding.observation, **{fault: values[fault]}
            )
        with pytest.raises(OperationError) as error:
            snapshot.verify_copy(service, binding, data)
        assert error.value.issue == (
            Issue.CANCELLED if fault == "cancel" else Issue.CONFIG_CONFLICT
        )


def test_other_thread_and_exception_cannot_retain_authority(source):
    service, binding, _, _, _ = source
    with (
        pytest.raises(ValueError, match="disposable"),
        snapshots.source_snapshot(service, binding) as snapshot,
    ):
        with ThreadPoolExecutor(max_workers=1) as worker:
            future = worker.submit(snapshot.reuse, service, binding)
            with pytest.raises(OperationError) as error:
                future.result(timeout=2)
            assert error.value.issue == Issue.CONFIG_CONFLICT
        raise ValueError("disposable worker failure")
    assert not snapshot._definitions
    with pytest.raises(OperationError):
        snapshot.definitions()


@pytest.mark.parametrize("fault", ["action", "destination", "mode", "password"])
def test_reuse_is_exclusive_to_same_mode_in_place_replacement(source, fault):
    service, binding, _, _, _ = source
    with snapshots.source_snapshot(service, binding) as snapshot:
        destination = Path(binding.path)
        mode, password, action = binding.observation.protection, None, "replace"
        if fault == "action":
            action = "restore"
        elif fault == "destination":
            destination = destination.with_name("export.conf")
        elif fault == "mode":
            mode = ConfigProtectionMode.ENCRYPTED
        else:
            password = "disposable-password"
        with pytest.raises(OperationError) as error:
            ConfigCommit(service).prepare(
                binding, destination, mode, password, action, source_snapshot=snapshot
            )
        assert error.value.issue == Issue.CONFIG_CONFLICT
        service.definitions.assert_called_once()
