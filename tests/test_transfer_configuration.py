"""Transfer readback tolerates equivalent config revisions without changing scope."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_live_configuration import live as live
from test_live_configuration import token
from test_transfer_safety import safety as safety

from btclone.application import transfer_configuration, transfer_safety
from btclone.application.transfer_configuration import refresh
from btclone.application.transfer_safety import PreparedTransfer, revalidate
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    LaunchContext,
)
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint


@pytest.fixture
def readback(live, monkeypatch):
    evidence, definitions = live
    binding = evidence.binding
    context = LaunchContext(str(__file__), "0" * 64, binding, binding.cwd)
    current = replace(binding.observation, sha256="1" * 64, identity="replacement")
    service = SimpleNamespace(
        repository=SimpleNamespace(active=lambda: binding, save=MagicMock()),
        require_idle=MagicMock(),
        context=lambda b: replace(context, binding=b),
        discover=MagicMock(return_value=binding.path),
        definitions=MagicMock(return_value=definitions),
    )
    monkeypatch.setattr(transfer_configuration, "observe", lambda path: current)
    return service, context, evidence, definitions, current


@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_same_source_renewal_and_unrelated_edits_preserve_transfer_evidence(
    readback, source, mode
):
    service, context, evidence, definitions, current = readback
    binding = replace(
        context.binding,
        source=source,
        observation=replace(context.binding.observation, protection=mode),
    )
    context = replace(context, binding=binding)
    service.repository.active = lambda: binding
    service.context = lambda b: replace(context, binding=b)
    current = replace(current, protection=mode)
    evidence = LiveConfiguration.capture(binding, definitions, evidence.names)
    definitions["cloud"]["token"] = token(
        access_token="renewed-canary", expiry="2026-10-26T20:00:00Z"
    )
    definitions["unrelated"]["type"] = "memory"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(transfer_configuration, "observe", lambda p: current)
        refresh(service, context, evidence)
    fresh = replace(binding, observation=current)
    service.repository.save.assert_called_once_with(fresh, binding)
    service.definitions.assert_called_once_with(fresh)
    assert "canary" not in repr(evidence)
    assert evidence.binding == binding


@pytest.mark.parametrize(
    "remote,field,value",
    [
        ("cloud", "token", token(refresh_token="another-grant")),
        ("cloud", "token", "malformed"),
        ("cloud", "client_id", "another-client"),
        ("cloud", "unknown", "new-option"),
        ("wrapped", "password", "different-key"),
        ("wrapped", "remote", "cloud:another-path"),
    ],
)
def test_changed_transfer_options_never_publish_a_compatible_revision(
    readback, remote, field, value
):
    service, context, evidence, definitions, _ = readback
    definitions[remote][field] = value
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        refresh(service, context, evidence)
    service.repository.save.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("target", "C:/different-config"),
        ("protection", ConfigProtectionMode.ENCRYPTED),
        ("writable", False),
        ("private", False),
    ],
)
def test_changed_config_target_protection_or_access_requires_new_review(
    readback, monkeypatch, field, value
):
    service, context, evidence, _, current = readback
    monkeypatch.setattr(
        transfer_configuration, "observe", lambda p: replace(current, **{field: value})
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        refresh(service, context, evidence)
    service.definitions.assert_not_called()
    service.repository.save.assert_not_called()


@pytest.mark.parametrize(
    "change",
    ["source", "executable", "default", "environment", "race", "pending", "missing"],
)
def test_source_switches_readback_races_and_pending_transactions_cannot_refresh(
    readback, monkeypatch, change
):
    service, context, evidence, definitions, current = readback
    if change == "source":
        service.repository.active = lambda: replace(
            context.binding, config_id=str(uuid4())
        )
    elif change == "executable":
        service.context = lambda b: replace(
            context, binding=b, executable_hash="2" * 64
        )
    elif change == "default":
        context = replace(
            context,
            binding=replace(context.binding, source=ConfigSourceMode.RCLONE_DEFAULT),
        )
        service.repository.active = lambda: context.binding
        service.context = lambda b: replace(context, binding=b)
        service.discover.return_value = "C:/another-config"
    elif change == "environment":
        context = replace(
            context,
            binding=replace(
                context.binding, location_context=(("RCLONE_CONFIG", "original"),)
            ),
        )
        service.repository.active = lambda: context.binding
        service.context = lambda b: replace(context, binding=b)
        monkeypatch.setattr(
            transfer_configuration,
            "location_context",
            lambda source: (("RCLONE_CONFIG", "changed"),),
        )
    elif change == "race":
        monkeypatch.setattr(
            transfer_configuration,
            "observe",
            MagicMock(side_effect=[current, replace(current, sha256="2" * 64)]),
        )
    elif change == "pending":
        service.require_idle.side_effect = OperationError(Issue.CONFIG_RECOVERY)
    else:
        service.repository.active = lambda: None
    with pytest.raises(OperationError):
        refresh(service, context, evidence)
    service.repository.save.assert_not_called()


def test_unchanged_revision_uses_normal_preflight_without_extra_readback(
    readback, monkeypatch
):
    service, context, evidence, _, _ = readback
    monkeypatch.setattr(
        transfer_configuration, "observe", lambda p: context.binding.observation
    )
    refresh(service, context, evidence)
    service.definitions.assert_not_called()
    service.repository.save.assert_not_called()


@pytest.mark.parametrize(
    "field", ["source", "destination", "backup", "local_roots", "context"]
)
def test_revalidated_resolved_transfer_and_executable_stay_pinned(
    readback, monkeypatch, field
):
    service, context, evidence, _, current = readback
    previous = PreparedTransfer(
        context, "source:", "target:", "target:versions", ("C:/local",), evidence
    )
    fresh = replace(
        previous,
        context=replace(context, binding=replace(context.binding, observation=current)),
    )
    changes = {
        "context": replace(fresh.context, executable_hash="3" * 64),
        "local_roots": ("C:/changed",),
    }
    fresh = replace(fresh, **{field: changes.get(field, "changed:")})
    monkeypatch.setattr(transfer_safety, "prepare", lambda *a: fresh)
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        revalidate(SimpleNamespace(service=service), object(), previous)


def test_revalidation_requires_session_evidence_and_accepts_equivalent_preparation(
    readback, monkeypatch
):
    service, context, evidence, _, current = readback
    previous = PreparedTransfer(
        context, "source:", "target:", "", configuration=evidence
    )
    fresh = replace(
        previous,
        context=replace(context, binding=replace(context.binding, observation=current)),
    )
    monkeypatch.setattr(transfer_safety, "prepare", lambda *a: fresh)
    assert revalidate(SimpleNamespace(service=service), object(), previous) == fresh
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        revalidate(
            SimpleNamespace(service=service),
            object(),
            replace(previous, configuration=None),
        )


@pytest.mark.parametrize(
    "remote,field,value",
    [
        ("wrapped", "remote", "first:another-folder"),
        ("first", "url", "http://127.0.0.1/another-source"),
        ("second", "url", "http://127.0.0.1/another-target"),
    ],
)
def test_preparation_captures_every_wrapper_and_endpoint_dependency(
    safety, remote, field, value
):
    remotes, profile, definitions, rows, root = safety
    definitions["wrapped"] = {"type": "alias", "remote": "first:prefix"}
    profile = replace(
        profile,
        source=Endpoint("incoming", rows[2].remote_id),
        backup=Endpoint("versions", rows[1].remote_id),
    )
    prepared = transfer_safety.prepare(remotes, profile)
    assert prepared.configuration.names == ("first", "second", "wrapped")
    definitions["unrelated"] = {"type": "local", "token": "unrelated-canary"}
    prepared.configuration.require_compatible(definitions)
    definitions[remote][field] = value
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        prepared.configuration.require_compatible(definitions)
