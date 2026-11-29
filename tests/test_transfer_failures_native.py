"""Native failure dialogs retain selectable evidence without repeating on polls."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import wx
from test_transfers import log_error, run

from btclone.domain.models import Issue, Language, Settings
from btclone.domain.transfers import TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame
from btclone.ui.transfer_history import TransferHistory
from btclone.ui.transfer_text import run_state_text


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("preview", [False, True])
def test_failed_run_opens_one_selectable_dialog_and_preserves_focus(
    language, preview, monkeypatch
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    view, history_view = frame.transfers, frame.transfer_history
    frame.Show()
    frame.notebook.SetSelection(frame.notebook.FindPage(view))
    view.table.SetFocus()
    app.Yield()
    message = (
        "Failed to copy: 503 Service Unavailable\nhttps://user:private-canary@host/path"
    )
    ui = SimpleNamespace(
        service=SimpleNamespace(error_output=lambda _: ((message,), False)),
        view=view,
        history_view=history_view,
        owner=SimpleNamespace(
            frame=frame,
            busy=False,
            closing=False,
            service=SimpleNamespace(settings=Settings()),
        ),
        loaded=True,
        _=view._,
        reload=MagicMock(),
    )
    history = TransferHistory(ui)
    failed = log_error(
        run(state=TransferState.FAILED, preview=preview, issue=Issue.TRANSFER_FAILED),
        "Failed to copy: 503 Service Unavailable https://user:private-canary@host/path",
    )
    observed, errors, copied = [], [], []
    monkeypatch.setattr(
        "btclone.ui.dialogs.copy_text", lambda value: copied.append(value) or True
    )
    original = wx.Dialog.ShowModal

    def show(dialog):
        def inspect():
            try:
                assert dialog.GetTitle() == ui._(
                    "Preview failed" if preview else "Transfer failed"
                )
                fields = [c for c in dialog.GetChildren() if isinstance(c, wx.TextCtrl)]
                assert len(fields) == 3
                summary, technical, original_text = fields
                assert wx.Window.FindFocus() == summary
                assert original_text.GetValue() == message
                for field in fields:
                    assert isinstance(field.GetPrevSibling(), wx.StaticText)
                    assert not field.IsEditable()
                    field.SelectAll()
                    assert field.GetStringSelection() == field.GetValue()
                assert run_state_text(failed, ui._) in summary.GetValue()
                copy = next(
                    child
                    for child in dialog.GetChildren()
                    if isinstance(child, wx.Button)
                    and child.GetLabel() == ui._("&Copy details")
                )
                original_label = original_text.GetPrevSibling()
                assert technical.GetNextSibling() == copy
                assert copy.GetNextSibling() == original_label
                assert technical.GetRect().GetBottom() < copy.GetRect().GetTop()
                assert copy.GetRect().GetBottom() < original_label.GetRect().GetTop()
                copy.GetEventHandler().ProcessEvent(
                    wx.CommandEvent(wx.EVT_BUTTON.typeId, copy.GetId())
                )
                assert copied == [technical.GetValue()]
                assert "503" in copied[0] and "private-canary" not in copied[0]
                assert failed.profile.name not in copied[0]
                history.notify(failed)  # A nested poll cannot open another modal.
                observed.append(True)
            except BaseException as exc:
                errors.append(exc)
            finally:
                dialog.EndModal(wx.ID_OK)

        wx.CallAfter(inspect)
        return original(dialog)

    monkeypatch.setattr(wx.Dialog, "ShowModal", show)
    try:
        history.notify(failed)
        history.notify(failed)
        assert observed == [True] and not errors, errors
        assert wx.Window.FindFocus() == view.table
        history_view.runs = (failed,) * 200
        history.enable()
        assert history_view.older.IsEnabled() and not history_view.newest.IsEnabled()
        history.older()
        assert history.before == failed.run_id
        history.enable()
        assert history_view.newest.IsEnabled()
        history.newest()
        assert not history.before and ui.reload.call_count == 2
        latest = replace(
            failed, state=TransferState.SUCCEEDED, issue=Issue.NONE, diagnostics=()
        )
        view.render((failed.profile,), (latest,))
        history_view.render((failed,))
        assert view.latest_runs == (latest,)
        assert view.table.GetItemText(0, 2) == ui._("Completed")
        assert history_view.table.GetItemText(0, 1) == ui._(
            "Preview failed" if preview else "Failed / partial results possible"
        )
        assert failed.diagnostics and failed.state == TransferState.FAILED
    finally:
        frame.Destroy()
        app.Yield()
        app.Destroy()
