"""Private, bounded vault exclusion must never continue after lock failure."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import pywintypes
import win32event

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import credential_lock


@pytest.mark.parametrize(
    "result", [win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED]
)
@pytest.mark.parametrize("failed_body", [False, True])
def test_private_lease_releases_owned_mutex_after_success_or_failure(
    monkeypatch, result, failed_body
):
    handle = MagicMock()
    create, wait, release = (
        MagicMock(return_value=handle),
        MagicMock(return_value=result),
        MagicMock(),
    )
    attributes = SimpleNamespace()
    monkeypatch.setattr(credential_lock, "user_sid", lambda: "test-user-sid")
    monkeypatch.setattr(credential_lock, "private_descriptor", lambda: "private-acl")
    monkeypatch.setattr(
        credential_lock.win32security, "SECURITY_ATTRIBUTES", lambda: attributes
    )
    monkeypatch.setattr(credential_lock.win32event, "CreateMutex", create)
    monkeypatch.setattr(credential_lock.win32event, "WaitForSingleObject", wait)
    monkeypatch.setattr(credential_lock.win32event, "ReleaseMutex", release)
    try:
        with credential_lock.credential_lease():
            assert attributes.SECURITY_DESCRIPTOR == "private-acl"
            create.assert_called_once_with(
                attributes, False, "Global\\btClone-vault-test-user-sid"
            )
            wait.assert_called_once_with(handle, 5000)
            release.assert_not_called()
            if failed_body:
                raise ValueError("fixture body failed")
    except ValueError:
        assert failed_body
    release.assert_called_once_with(handle)
    handle.Close.assert_called_once()


@pytest.mark.parametrize("native_error", [False, True])
def test_unavailable_mutex_never_enters_vault_scope(monkeypatch, native_error):
    handle, release = MagicMock(), MagicMock()
    monkeypatch.setattr(credential_lock, "private_descriptor", lambda: None)
    monkeypatch.setattr(credential_lock, "user_sid", lambda: "test-user-sid")
    monkeypatch.setattr(credential_lock.win32event, "CreateMutex", lambda *args: handle)
    wait = MagicMock(return_value=win32event.WAIT_TIMEOUT)
    if native_error:
        wait.side_effect = pywintypes.error(
            5, "WaitForSingleObject", "fixture access denied"
        )
    monkeypatch.setattr(credential_lock.win32event, "WaitForSingleObject", wait)
    monkeypatch.setattr(credential_lock.win32event, "ReleaseMutex", release)
    with pytest.raises(OperationError) as failure, credential_lock.credential_lease():
        pytest.fail("Unavailable exclusion must not access the vault")
    assert failure.value.issue == Issue.CREDENTIAL
    release.assert_not_called()
    handle.Close.assert_called_once()
