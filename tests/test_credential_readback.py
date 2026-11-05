"""Confirm immutable vault writes without repeating writes or accepting conflicts."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from btclone.domain.configuration import CredentialReference
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import credentials


@pytest.fixture
def vault(monkeypatch):
    clock = [0.0]
    result = SimpleNamespace(
        persist=2,
        get_password=MagicMock(),
        set_password=MagicMock(),
        delete_password=MagicMock(),
    )
    monkeypatch.setattr(credentials, "backend", lambda: result)
    monkeypatch.setattr(credentials, "credential_lease", nullcontext)

    def advance(_):
        clock[0] += 0.25

    monkeypatch.setattr(
        credentials,
        "time",
        SimpleNamespace(monotonic=lambda: clock[0], sleep=advance),
        raising=False,
    )
    return result, clock


def test_missing_write_readback_waits_for_visibility_without_rewriting(vault):
    backend, clock = vault
    reference = CredentialReference.new(str(uuid4()))
    backend.get_password.side_effect = [None, None, None, "fixture-unlock"]
    credentials.WindowsCredentialStore().store(reference, "fixture-unlock")
    backend.set_password.assert_called_once_with(
        reference.service, reference.username, "fixture-unlock"
    )
    backend.delete_password.assert_not_called()
    assert 0 < clock[0] <= 1


@pytest.mark.parametrize("observed", [None, "different-unlock", ""])
def test_unconfirmed_or_conflicting_readback_fails_closed(vault, observed):
    backend, clock = vault
    reference = CredentialReference.new(str(uuid4()))
    backend.get_password.side_effect = lambda service, username: (
        None if username is None else observed
    )
    with pytest.raises(OperationError) as failure:
        credentials.WindowsCredentialStore().store(reference, "fixture-unlock")
    assert failure.value.issue == Issue.CREDENTIAL
    backend.set_password.assert_called_once()
    backend.delete_password.assert_not_called()
    assert clock[0] == (1 if observed is None else 0)


def test_existing_generation_is_never_rewritten_or_waited_out(vault):
    backend, clock = vault
    backend.get_password.return_value = "existing-unlock"
    with pytest.raises(OperationError):
        credentials.WindowsCredentialStore().store(
            CredentialReference.new(str(uuid4())), "fixture-unlock"
        )
    backend.set_password.assert_not_called()
    assert clock[0] == 0
