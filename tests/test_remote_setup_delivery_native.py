"""Real setup questions remain cancellable after worker admission failures."""

import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import wx
from native_focus_helpers import focus_state
from native_setup_helpers import click, fixture_io, read_on_worker
from native_setup_helpers import native_setup as native_setup
from test_native import app as app
from test_native import pump

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue
from btclone.ui.controller import MAX_PENDING_ACTIONS


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("has_setup", [False, True])
@pytest.mark.parametrize("failure", ["queue", "executor"])
def test_setup_admission_failure_preserves_config_and_allows_explicit_cancel(
    app, native_setup, monkeypatch, mode, has_setup, failure
):
    service, remotes, form, setup, closed = native_setup(
        mode,
        ConfigSourceMode.EXPLICIT_PATH,
        backend="dropbox" if has_setup else "local",
        name="rejected-native-step",
    )
    owner = setup.owner
    path = Path(read_on_worker(app, setup, service.repository.active).path)
    before = fixture_io(app, path.read_bytes)
    if has_setup:
        setup.browser.SetValue(False)
        click(form.next)
        pump(app, lambda: setup.question is not None and not owner.busy, timeout=45)
        before = fixture_io(app, path.read_bytes)
    continuation = remotes.setup
    assert (continuation is not None) == has_setup
    errors = []
    monkeypatch.setattr(owner, "error", errors.append)
    work = MagicMock(wraps=remotes.abort if has_setup else remotes.begin)
    monkeypatch.setattr(remotes, "abort" if has_setup else "begin", work)
    release = threading.Event()

    def held():
        assert release.wait(10), "Test-owned background gate was not released"

    try:
        with monkeypatch.context() as patch:
            if failure == "queue":
                owner.submit(held, lambda _: None, "configuration", background=True)
                for _ in range(MAX_PENDING_ACTIONS):
                    owner.submit(lambda: None, lambda _: None, "configuration")
                issue = Issue.WORK_QUEUE_FULL
            else:
                patch.setattr(
                    owner.executor,
                    "submit",
                    MagicMock(side_effect=RuntimeError("private-admission-canary")),
                )
                issue = Issue.UNEXPECTED
            click(setup.cancel if has_setup else form.next)
            pump(app, lambda: bool(errors))
            assert errors == [issue]
            assert not setup.busy and not setup.cancelled
            assert not setup.authorizing
            assert setup.cancel.IsEnabled() and not form.next.IsEnabled()
            assert setup.status.IsShownOnScreen() and not setup.status.IsEditable()
            assert wx.Window.FindFocus() == setup.status, focus_state(setup.status)
            assert not closed and remotes.setup is continuation
            assert "canary" not in setup.status.GetValue()
            work.assert_not_called()
    finally:
        release.set()
    pump(app, lambda: not owner.busy, timeout=45)
    assert fixture_io(app, path.read_bytes) == before
    click(setup.cancel)
    pump(app, lambda: bool(closed) and not owner.busy, timeout=45)
    assert closed == [wx.ID_CANCEL] and remotes.setup is None
    assert work.call_count == (1 if has_setup else 0)
    assert errors == [issue]
    assert fixture_io(app, path.read_bytes) == before
    assert {row.name for row in read_on_worker(app, setup, remotes.list)} == (
        {"unrelated", "rejected-native-step"} if has_setup else {"unrelated"}
    )
