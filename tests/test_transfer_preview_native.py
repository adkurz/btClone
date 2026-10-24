"""Combined preparation/review progress stays cancellable and never auto-starts."""

import threading

import pytest
import wx
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, Language
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.localization import Translation
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_preview import TransferPreviewDialog


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("action", ["button", "escape", "close"])
def test_preview_dialog_cancellation_waits_and_observed_counts_remain_selectable(
    language, action
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    app.Yield()
    _ = Translation(language).gettext
    requests, errors = [], []
    dialog = TransferPreviewDialog(parent, _, lambda: requests.append(True))

    def inspect():
        try:
            assert dialog.IsModal() and not parent.IsEnabled()
            assert wx.Window.FindFocus() == dialog.cancel_button
            assert not any(isinstance(child, wx.Gauge) for child in dialog.Children)
            assert (
                dialog.status.GetLabel().split()
                == _(
                    "Comparing source and destination. The total amount of work is unknown. No transfer starts before your confirmation."
                ).split()
            )
            assert isinstance(dialog.metrics.GetPrevSibling(), wx.StaticText)
            dialog.update(run(added=7, changed=2, removed=3))
            assert "7" in dialog.metrics.GetValue()
            assert _("Unknown") in dialog.metrics.GetValue()
            assert not dialog.metrics.IsEditable()
            dialog.metrics.SelectAll()
            assert dialog.metrics.GetStringSelection() == dialog.metrics.GetValue()
            if action == "close":
                dialog.Close()
            else:
                # Escape dispatches wx.ID_CANCEL on native dialogs.
                event = wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_CANCEL)
                target = dialog if action == "escape" else dialog.cancel_button
                target.GetEventHandler().ProcessEvent(event)
            assert requests == [True] and dialog.cancelled
            assert dialog.IsModal() and not dialog.cancel_button.IsEnabled()
            dialog.request_cancel()
            assert requests == [True]
            assert (
                dialog.status.GetLabel().split()
                == _(
                    "Cancelling preview; waiting for the owned process to exit."
                ).split()
            )
        except BaseException as exc:
            errors.append(exc)
        finally:
            dialog.finish()

    # Keep the modal loop active before checking delayed observations/cancellation.
    inspect_later = wx.CallLater(600, inspect)
    try:
        dialog.ShowModal()
        assert not errors, errors
        assert parent.IsEnabled()
    finally:
        inspect_later.Stop()
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES[:2])
def test_cancel_during_preview_preparation_never_opens_review_or_launches(
    native_mount, monkeypatch
):
    state, owner = native_mount, native_mount.owner
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    state.mounts.transfer_workloads = service.active
    p = TransferProfile.new(
        state.read_on_worker(lambda: state.config.repository.active().config_id),
        "cancel preparation",
        Endpoint(str(state.backend)),
        Endpoint(str(state.root / "cancel-output")),
    )
    state.read_on_worker(lambda: service.save(p))
    ui.reload()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    owner.frame.notebook.SetSelection(owner.frame.notebook.FindPage(ui.view))
    ui.view.table.Select(0)
    ui.view.table.SetFocus()
    state.app.Yield()
    release = threading.Event()
    original_preview = service.preview
    original_modal = TransferPreviewDialog.ShowModal
    calls, reviews = [], []

    def held_preview(*args, **kwargs):
        assert release.wait(8)
        calls.append(True)
        return original_preview(*args, **kwargs)

    def show(dialog):
        def cancel():
            assert ui.preparing and owner.busy
            ui.start()  # Reentrant activation must not queue a duplicate preview.
            dialog.request_cancel()
            assert dialog.IsModal()
            release.set()

        wx.CallAfter(cancel)
        return original_modal(dialog)

    monkeypatch.setattr(service, "preview", held_preview)
    monkeypatch.setattr(TransferPreviewDialog, "ShowModal", show)
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer",
        lambda *args: reviews.append(True) or True,
    )
    ui.start()
    assert calls == [True] and not reviews
    assert state.errors == [Issue.CANCELLED]
    state.errors.clear()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    assert not service.active() and not ui.preparing and ui.preview_dialog is None
    assert not ui.review_id and service.review is None
    assert not state.read_on_worker(service.history)
    assert not state.read_on_worker(lambda: (state.root / "cancel-output").exists())
    assert wx.Window.FindFocus() == ui.view.table
    ui.next_poll = float("inf")
