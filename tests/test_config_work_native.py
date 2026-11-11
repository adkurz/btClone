"""Native work-file review, selection, consent, worker cleanup and focus return."""

import pytest
import wx
from test_config_native import click
from test_config_work import artifact, inventory
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.config_work import WorkKind, WorkState
from btclone.domain.models import Issue, Language
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_work import receipt_path, release
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize(
    "action",
    ["cancel", "decline", "delete", "stale", "paging", "compact", "unverified"],
)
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
    if action == "unverified":
        receipt_path(service.repository.directory, unused).unlink()
    second = artifact(service, WorkKind.TEST)
    active = artifact(service, active=True)
    observed = []
    geometry = []
    reports = []
    confirmations = []
    filtered_paths = set()
    frame.Show()
    config.open()
    original_modal = wx.Dialog.ShowModal
    area = wx.Rect(40, 50, 460, 340)
    if action == "compact":
        monkeypatch.setattr(wx.Display, "GetClientArea", lambda display: area)
    if action == "paging":
        monkeypatch.setattr("btclone.application.config_work.PAGE_SIZE", 1)

    def modal(dialog):
        controls = list(dialog.GetChildren())
        if dialog.GetTitle() == "Work file cleanup results":
            details = next(
                child for child in controls if isinstance(child, wx.TextCtrl)
            )
            assert details.GetWindowStyle() & wx.TE_READONLY
            reports.append(details.GetValue())
            wx.CallAfter(dialog.EndModal, wx.ID_OK)
            return original_modal(dialog)
        assert dialog.GetTitle() == "Configuration work files"
        choices = next(child for child in controls if isinstance(child, wx.ListBox))
        details = next(child for child in controls if isinstance(child, wx.TextCtrl))
        assert isinstance(controls[controls.index(choices) - 1], wx.StaticText)
        assert isinstance(controls[controls.index(details) - 1], wx.StaticText)
        assert details.GetWindowStyle() & wx.TE_READONLY
        if action == "paging":
            checkbox = next(
                child for child in controls if isinstance(child, wx.CheckBox)
            )
            forward = dialog.FindWindow(wx.ID_FORWARD)
            # Windows makes the focused navigation button the temporary default
            # on an empty page. Enter must never select removal on page entry.
            default = (
                wx.ID_FORWARD
                if not choices.GetCount() and forward.IsEnabled()
                else wx.ID_CANCEL
            )
            assert dialog.GetDefaultItem().GetId() == default
            assert checkbox.GetLabel() and forward.GetLabel()
            assert choices.GetCount() <= 1
            if not checkbox.GetValue():
                assert forward.IsEnabled()

                def filter_files():
                    checkbox.SetValue(True)
                    checkbox.GetEventHandler().ProcessEvent(
                        wx.CommandEvent(wx.EVT_CHECKBOX.typeId, checkbox.GetId())
                    )

                wx.CallAfter(filter_files)
            else:
                filtered_paths.update(
                    label.rsplit(" | ", 1)[-1] for label in choices.GetItems()
                )
                assert str(active) not in filtered_paths
                if forward.IsEnabled():
                    wx.CallAfter(click, forward)
                else:
                    assert filtered_paths == {str(unused), str(second)}
                    observed.append(True)
                    wx.CallAfter(dialog.EndModal, wx.ID_CANCEL)
            return original_modal(dialog)
        assert dialog.GetDefaultItem().GetId() == wx.ID_CANCEL
        items = inventory(config.work_files.service)
        if action == "compact":
            assert dialog.FindWindow(wx.ID_DELETE).IsEnabled()

        def select(*indices):
            for index in choices.GetSelections():
                choices.Deselect(index)
            for index in indices:
                choices.SetSelection(index)
            choices.GetEventHandler().ProcessEvent(
                wx.CommandEvent(wx.EVT_LISTBOX.typeId, choices.GetId())
            )

        for index, item in enumerate(items):
            select(index)
            assert item.path in details.GetValue()
            assert dialog.FindWindow(wx.ID_DELETE).IsEnabled() == item.can_remove
            assert "[local]" not in details.GetValue()
            if item.state == WorkState.ACTIVE:
                assert not dialog.FindWindow(wx.ID_DELETE).IsEnabled()
        observed.append(True)
        if action == "cancel" or len(observed) > 1:
            result = wx.ID_CANCEL
        else:
            removable = [index for index, item in enumerate(items) if item.can_remove]
            assert len(removable) == 2
            select(
                *removable,
                next(i for i, item in enumerate(items) if not item.can_remove),
            )
            assert not dialog.FindWindow(wx.ID_DELETE).IsEnabled()
            select(*removable)
            assert dialog.FindWindow(wx.ID_DELETE).IsEnabled()
            assert all(str(path) in details.GetValue() for path in (unused, second))
            result = wx.ID_DELETE

        def close_review():
            if action == "compact":
                buttons = [
                    dialog.FindWindow(key)
                    for key in (wx.ID_DELETE, wx.ID_REFRESH, wx.ID_CANCEL)
                ]
                geometry.append(
                    (
                        dialog.GetScreenRect(),
                        wx.Rect(dialog.ClientToScreen((0, 0)), dialog.GetClientSize()),
                        [
                            (control.IsShownOnScreen(), control.GetScreenRect())
                            for control in controls
                        ],
                    )
                )
                click(buttons[0])
            else:
                dialog.EndModal(result)

        wx.CallAfter(close_review)
        return original_modal(dialog)

    def consent(parent, title, message):
        if action == "unverified":
            assert title == "Remove unverified work files"
        confirmations.append(message)
        if action == "stale":
            unused.write_bytes(b"independent change after review")
        return action not in {"decline", "compact"}

    monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
    monkeypatch.setattr("btclone.ui.config_work.confirmation", consent)
    try:
        button = config.view.buttons["work_files"]
        click(button)
        pump(app, lambda: bool(observed or errors) and not owner.busy, timeout=20)
        assert not errors
        if action in {"delete", "stale", "unverified"}:
            pump(app, lambda: len(observed) == 2 and not owner.busy, timeout=20)
            assert not second.exists()
            assert len(confirmations) == 1 and not errors
            (report,) = reports
            assert str(unused.parent if action == "unverified" else unused) in report
            assert str(second) in report
            if action == "stale":
                assert Issue.CONFIG_CONFLICT.value in report
                assert unused.read_bytes() == b"independent change after review"
            else:
                assert not unused.exists()
        else:
            assert unused.exists() and second.exists() and not errors and not reports
            assert len(confirmations) == int(action in {"decline", "compact"})
        assert active.exists()
        if action == "compact":
            ((bounds, client, controls),) = geometry
            assert area.Contains(bounds)
            assert all(
                shown and rect.width > 0 and rect.height > 0 and client.Contains(rect)
                for shown, rect in controls
            )
        assert wx.Window.FindFocus() == button
    finally:
        release(service.repository.directory, active)
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
