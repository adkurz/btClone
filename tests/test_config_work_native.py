"""Native work-file review, selection, consent, worker cleanup and focus return."""

import pytest
import wx
from test_config_native import click
from test_config_work import artifact
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.config_work import WorkState
from btclone.domain.models import Language
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_work import release
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("action", ["cancel", "delete", "stale"])
def test_work_files_native_review_preserves_active_and_returns_focus(
    app, configs, monkeypatch, action
):
    service, root = configs
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    config = owner.configuration
    errors = []
    owner.error = errors.append
    unused = artifact(service)
    active = artifact(service, active=True)
    observed = []
    confirmations = []
    frame.Show()
    config.open()
    original_modal = wx.Dialog.ShowModal

    def modal(dialog):
        assert dialog.GetTitle() == "Configuration work files"
        controls = list(dialog.GetChildren())
        choices = next(child for child in controls if isinstance(child, wx.ListBox))
        details = next(child for child in controls if isinstance(child, wx.TextCtrl))
        assert isinstance(controls[controls.index(choices) - 1], wx.StaticText)
        assert isinstance(controls[controls.index(details) - 1], wx.StaticText)
        assert details.GetWindowStyle() & wx.TE_READONLY
        assert dialog.GetDefaultItem().GetId() == wx.ID_CANCEL
        items = config.work_files.service.inventory()
        for index, item in enumerate(items):
            choices.SetSelection(index)
            choices.GetEventHandler().ProcessEvent(
                wx.CommandEvent(wx.EVT_LISTBOX.typeId, choices.GetId())
            )
            assert item.path in details.GetValue()
            assert dialog.FindWindow(wx.ID_DELETE).IsEnabled() == item.removable
            assert "[local]" not in details.GetValue()
            if item.state == WorkState.ACTIVE:
                assert not dialog.FindWindow(wx.ID_DELETE).IsEnabled()
        observed.append(True)
        if action == "cancel" or len(observed) > 1:
            result = wx.ID_CANCEL
        else:
            choices.SetSelection(
                next(
                    index
                    for index, item in enumerate(items)
                    if item.path == str(unused)
                )
            )
            result = wx.ID_DELETE
        wx.CallAfter(dialog.EndModal, result)
        return original_modal(dialog)

    def consent(parent, title, message):
        confirmations.append(message)
        if action == "stale":
            unused.write_bytes(b"independent change after review")
        return True

    monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
    monkeypatch.setattr("btclone.ui.config_work.confirmation", consent)
    try:
        button = config.view.buttons["work_files"]
        click(button)
        pump(app, lambda: bool(observed) and not owner.busy, timeout=20)
        if action == "delete":
            pump(app, lambda: len(observed) == 2 and not owner.busy, timeout=20)
            assert not unused.exists()
            assert len(confirmations) == 1 and not errors
        elif action == "stale":
            assert errors and unused.read_bytes() == b"independent change after review"
        else:
            assert unused.exists() and not confirmations and not errors
        assert active.exists()
        assert wx.Window.FindFocus() == button
    finally:
        release(service.repository.directory, active)
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
