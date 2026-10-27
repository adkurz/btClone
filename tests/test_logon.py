"""Fail closed if Windows cannot identify the current logon; release token handles."""

from unittest.mock import MagicMock

import pytest
import pywintypes

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.logon import logon_identity


@pytest.mark.parametrize(
    "error",
    [
        OSError("private error"),
        pywintypes.error(5, "OpenProcessToken", "access denied"),
    ],
)
def test_logon_failure_is_actionable(monkeypatch, error):
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.OpenProcessToken",
        MagicMock(side_effect=error),
    )
    with pytest.raises(OperationError, match="login_startup"):
        logon_identity()


def test_token_is_closed_after_query_failure(monkeypatch):
    token = MagicMock()
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.OpenProcessToken",
        lambda *args: token,
    )
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.GetTokenInformation",
        MagicMock(side_effect=OSError("private error")),
    )
    with pytest.raises(OperationError, match="login_startup"):
        logon_identity()
    token.Close.assert_called_once()


def test_same_luid_in_another_boot_is_a_new_occurrence(monkeypatch):
    token = MagicMock()
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.OpenProcessToken",
        lambda *args: token,
    )
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.GetTokenInformation",
        lambda *args: {"AuthenticationId": 123},
    )
    monkeypatch.setattr(
        "btclone.infrastructure.logon.boot_identity",
        MagicMock(side_effect=["boot-one", "boot-one", "boot-two"]),
    )
    assert logon_identity() == logon_identity()
    assert logon_identity() == "boot-two:123"
    assert token.Close.call_count == 3


def test_missing_boot_evidence_never_guesses_a_logon_key(monkeypatch):
    token = MagicMock()
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.OpenProcessToken",
        lambda *args: token,
    )
    monkeypatch.setattr(
        "btclone.infrastructure.logon.win32security.GetTokenInformation",
        lambda *args: {"AuthenticationId": 123},
    )
    monkeypatch.setattr(
        "btclone.infrastructure.logon.boot_identity",
        MagicMock(side_effect=OperationError(Issue.OUTCOME_UNKNOWN)),
    )
    with pytest.raises(OperationError, match="login_startup"):
        logon_identity()
    token.Close.assert_called_once()


@pytest.mark.integration
def test_real_boot_observation_remains_stable_without_installer_code():
    import threading

    from btclone.infrastructure.windows_boot import boot_identity

    assert boot_identity(threading.Event()) == boot_identity(threading.Event())


def test_boot_observation_rejects_missing_system_directory_and_invalid_reply(
    monkeypatch,
):
    import threading
    from pathlib import Path

    from native_faults import library

    from btclone.infrastructure import windows_boot

    kernel = library(GetSystemDirectoryW=lambda *args: 0)
    monkeypatch.setattr(windows_boot.c, "WinDLL", lambda *args, **kwargs: kernel)
    with pytest.raises(OperationError):
        windows_boot.system_directory()
    monkeypatch.setattr(
        windows_boot, "system_directory", lambda: Path("C:/Windows/System32")
    )
    for raw in (b"invalid", b"\xff"):
        monkeypatch.setattr(
            windows_boot, "run_probe", lambda *args, raw=raw, **kwargs: raw
        )
        with pytest.raises(OperationError, match="outcome_unknown"):
            windows_boot.boot_identity(threading.Event())
