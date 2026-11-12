"""Automatic checks are bounded and wait for a safe, visible transfer page."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, State
from btclone.ui.transfer_recovery import TransferRecovery


@pytest.fixture
def recovery(monkeypatch):
    owner = MagicMock(
        busy=False,
        closing=False,
        started=True,
        startup_discovery=False,
        selected=SimpleNamespace(state=State.READY),
    )
    owner.remotes.ready = False
    owner.frame.IsShown.return_value = True
    owner.frame.IsIconized.return_value = False
    owner.configuration.view.IsShown.return_value = False
    ui = MagicMock(owner=owner, loaded=True, preparing=False, preview_dialog=None)
    ui.service.active.return_value = False
    owner.frame.notebook.GetCurrentPage.return_value = ui.view
    result = TransferRecovery(ui)
    ui.failed.side_effect = result.request
    monkeypatch.setattr(
        "btclone.ui.transfer_recovery.wx.GetTopLevelWindows", lambda: []
    )
    return result


@pytest.mark.parametrize("page", ["view", "history_view"], ids=["profiles", "history"])
def test_automatic_recovery_is_once_per_blocked_episode_and_never_starts(
    recovery, page
):
    ui, owner = recovery.controller, recovery.controller.owner
    owner.frame.notebook.GetCurrentPage.return_value = getattr(ui, page)
    assert recovery.poll()
    owner.submit.assert_called_once_with(
        ui.service.recheck_configuration,
        recovery.checked,
        "configuration",
        failed=recovery.failed,
    )
    assert ui.review_id == ""
    recovery.checked(ConfigView(None, ConfigState.MISSING))
    owner.configuration.open.assert_not_called()
    for _ in range(5):
        assert not recovery.poll()
    assert owner.submit.call_count == 1
    owner.remotes.ready = True
    assert not recovery.poll()
    owner.remotes.ready = False
    assert recovery.poll()
    assert owner.submit.call_count == 2
    ui.service.preview.assert_not_called()
    ui.service.execute.assert_not_called()


@pytest.mark.parametrize(
    "issue",
    [
        Issue.CONFIG_CONFLICT,
        Issue.CREDENTIAL,
        Issue.CHANGED,
        Issue.REMOTE_STALE,
        Issue.RC,
    ],
)
def test_operation_failure_requests_a_check_even_with_stale_ready_ui(recovery, issue):
    recovery.controller.owner.remotes.ready = True
    recovery.request(issue)
    assert recovery.poll()
    recovery.checked(ConfigView(None, ConfigState.READY))
    assert not recovery.poll()
    recovery.controller.owner.configuration.open.assert_not_called()


@pytest.mark.parametrize("issue", [Issue.CONFIG_ACCESS, Issue.UNEXPECTED])
def test_readback_failure_does_not_retry_itself(recovery, issue):
    assert recovery.poll()
    recovery.failed(issue)
    for _ in range(5):
        assert not recovery.poll()
    assert recovery.controller.owner.submit.call_count == 1
    recovery.controller.failed.assert_called_once_with(issue)
    recovery.controller.owner.remotes.ready = True
    recovery.refresh()
    recovery.controller.reload.assert_called_once_with()


@pytest.mark.parametrize(
    "condition",
    [
        "active",
        "preparing",
        "preview",
        "busy",
        "closing",
        "hidden",
        "minimized",
        "other_page",
        "modal",
        "configuration_dialog",
        "startup",
        "not_loaded",
    ],
)
def test_automatic_check_waits_for_a_safe_visible_page(
    recovery, condition, monkeypatch
):
    import wx

    ui, owner = recovery.controller, recovery.controller.owner
    if condition == "active":
        ui.service.active.return_value = True
    elif condition in {"preparing", "busy", "closing"}:
        setattr(ui if condition == "preparing" else owner, condition, True)
    elif condition == "preview":
        ui.preview_dialog = object()
    elif condition == "hidden":
        owner.frame.IsShown.return_value = False
    elif condition == "minimized":
        owner.frame.IsIconized.return_value = True
    elif condition == "other_page":
        owner.frame.notebook.GetCurrentPage.return_value = object()
    elif condition == "modal":
        dialog = MagicMock(spec=wx.Dialog)
        dialog.IsModal.return_value = True
        monkeypatch.setattr(
            "btclone.ui.transfer_recovery.wx.GetTopLevelWindows", lambda: [dialog]
        )
    elif condition == "configuration_dialog":
        owner.configuration.view.IsShown.return_value = True
    elif condition == "startup":
        owner.startup_discovery = True
    elif condition == "not_loaded":
        ui.loaded = False
    assert not recovery.poll()
    owner.submit.assert_not_called()
    assert not recovery.attempted


def test_unrelated_errors_do_not_trigger_configuration_work(recovery):
    recovery.controller.owner.remotes.ready = True
    for issue in (Issue.TRANSFER_INPUT, Issue.CANCELLED, Issue.REMOTE_CONNECTION):
        recovery.request(issue)
        assert not recovery.poll()
    recovery.controller.owner.submit.assert_not_called()


def test_missing_rclone_only_opens_installations_on_explicit_refresh(recovery):
    owner = recovery.controller.owner
    owner.selected = None
    assert not recovery.poll()
    owner.open_installations.assert_not_called()
    recovery.refresh()
    owner.open_installations.assert_called_once_with()
    owner.submit.assert_not_called()
