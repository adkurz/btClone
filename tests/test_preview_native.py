"""Real native preview list, labels, async pages, renewal and explicit starts."""

import time
from types import SimpleNamespace

import pytest
import wx
from mnemonic_helpers import assert_unique_mnemonics, control_labels
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import SizeUnit
from btclone.domain.transfer_preview import PreviewSide, PreviewType
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_review_dialog import TransferReviewDialog


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
def test_real_review_list_search_details_and_older_preview_choices(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    unit = list(SizeUnit)[MOUNT_CASES.index((source, mode, language)) % 5]
    frame.transfers.size_unit = unit
    source = state.backend
    target = state.root / "preview-native-output"

    def prepare():
        folder = source / "nested"
        folder.mkdir()
        (folder / "Übertragung.txt").write_bytes(b"real native preview")
        p = TransferProfile.new(
            state.config.repository.active().config_id,
            "preview native",
            Endpoint(str(source)),
            Endpoint(str(target)),
        )
        service.save(p)

    state.read_on_worker(prepare)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    ui.next_poll = float("inf")
    ui.reload()
    pump(app, lambda: not owner.busy and ui.loaded)
    frame.transfers.table.Select(0)
    frame.transfers.table.SetFocus()
    original_modal = TransferReviewDialog.ShowModal
    errors, previews, details, warned = [], [], [], []
    review_results = []
    choices = (wx.ID_YES, wx.ID_CANCEL, wx.ID_NO)
    monkeypatch.setattr(
        "btclone.ui.preview_browser.show_details",
        lambda *args: details.append(args[-1]),
    )

    def choose(warning):
        review = warning.GetParent()
        assert isinstance(review, TransferReviewDialog) and review.IsModal()
        assert not warning.GetMessageDialogStyle() & (wx.NO_DEFAULT | wx.CANCEL_DEFAULT)
        labels = warning.GetYesLabel(), warning.GetNoLabel(), warning.GetCancelLabel()
        assert labels == (
            owner._("&Refresh preview"),
            owner._("Run transfer &anyway"),
            owner._("Cancel &transfer"),
        )
        assert_unique_mnemonics(labels)
        choice = choices[len(warned)]
        warned.append(review.run.run_id)
        return choice

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", choose)

    def reviewed(dialog):
        previews.append(dialog.run.run_id)
        assert len(warned) == len(previews) - 1
        browser, table = dialog.browser, dialog.browser.table
        deadline = time.monotonic() + 15
        step = 0

        def check():
            nonlocal step
            try:
                if time.monotonic() > deadline:
                    raise AssertionError("Native preview pages did not finish")
                if owner.busy or not browser.ready:
                    wx.CallLater(30, check)
                    return
                dialog.update()
                assert dialog.start.IsEnabled()
                assert dialog.GetDefaultItem() == dialog.cancel
                assert dialog.notebook.GetPrevSibling() == dialog.warning
                assert not dialog.warning.IsShown()
                assert not any(
                    isinstance(child, wx.TextCtrl) for child in dialog.GetChildren()
                )
                assert isinstance(browser.search.GetPrevSibling(), wx.StaticText)
                assert isinstance(table.GetPrevSibling(), wx.StaticText)
                assert isinstance(browser.count.GetPrevSibling(), wx.StaticText)
                assert (
                    not browser.count.IsEditable() and not dialog.summary.IsEditable()
                )
                assert table.GetColumn(0).GetText() == owner._("Name")
                assert table.GetColumn(1).GetText() == owner._("Changes on")
                assert table.GetColumn(4).GetText() == owner._("Size")
                if step == 0:
                    fields = (
                        browser.search,
                        browser.action,
                        browser.kind,
                        browser.side,
                        browser.sort,
                        browser.direction,
                        table,
                        browser.count,
                    )
                    keys = "natobeph"
                    for field, key in zip(fields, keys, strict=True):
                        label = field.GetPrevSibling()
                        assert isinstance(label, wx.StaticText)
                        caption = label.GetLabel()
                        assert caption.count("&") == 1
                        assert caption[caption.index("&") + 1].casefold() == key
                    assert_unique_mnemonics(
                        [
                            *control_labels(browser),
                            dialog.refresh.GetLabel(),
                            dialog.start.GetLabel(),
                            dialog.cancel.GetLabel(),
                        ]
                    )
                    browser.error = True
                    dialog.update()
                    assert not dialog.start.IsEnabled()
                    assert dialog.warning.IsShown()
                    dialog.accept()
                    assert dialog.IsModal()
                    browser.error = False
                    dialog.update()
                    assert dialog.start.IsEnabled()
                    assert not dialog.warning.IsShown()
                    dialog.key(
                        SimpleNamespace(
                            ControlDown=lambda: True, GetKeyCode=lambda: ord("F")
                        )
                    )
                    assert dialog.notebook.GetSelection() == 1
                    assert wx.Window.FindFocus() == browser.search
                    browser.search.ChangeValue("ÜBERTRAGUNG")
                    browser.kind.SetSelection(browser.kinds.index(PreviewType.FILE))
                    browser.side.SetSelection(
                        browser.sides.index(PreviewSide.DESTINATION)
                    )
                    browser.filter()
                    dialog.update()
                    assert not dialog.start.IsEnabled()
                    step = 1
                    wx.CallLater(30, check)
                    return
                assert table.GetItemCount() == 1
                assert table.GetItemText(0, 0) == "Übertragung.txt"
                assert table.GetItemText(0, 1) == owner._("Destination")
                expected = {
                    SizeUnit.AUTOMATIC: "0.02 KB",
                    SizeUnit.BYTES: "19.00 Bytes",
                    SizeUnit.KB: "0.02 KB",
                    SizeUnit.MB: "0.00 MB",
                    SizeUnit.GB: "0.00 GB",
                }[unit]
                assert table.GetItemText(0, 4) == expected
                table.Select(0)
                table.Focus(0)
                table.SetFocus()
                browser.selected()
                assert browser.details.IsEnabled()
                browser.show_details()
                assert "nested/Übertragung.txt" in details[-1]
                assert str(target) in details[-1]
                assert wx.Window.FindFocus() == table
                menus = []
                with monkeypatch.context() as patch:
                    patch.setattr(
                        table,
                        "PopupMenu",
                        lambda menu: menus.append(
                            [
                                (item.GetItemLabel(), item.IsEnabled())
                                for item in menu.GetMenuItems()
                            ]
                        ),
                    )
                    browser.context(
                        SimpleNamespace(GetPosition=lambda: wx.DefaultPosition)
                    )
                    rect = table.GetItemRect(0)
                    browser.context(
                        SimpleNamespace(
                            GetPosition=lambda: table.ClientToScreen(
                                wx.Point(rect.x + 3, rect.y + 3)
                            )
                        )
                    )
                assert menus[0] == menus[1] == [(owner._("Item &details"), True)]
                assert wx.Window.FindFocus() == table
                reviewed_run, prepared, timestamp = service.review
                service.review = reviewed_run, prepared, timestamp - 301
                dialog.update()
                assert dialog.start.IsEnabled()
                assert table.GetItemText(0) == "Übertragung.txt"
                assert len(warned) == len(previews) - 1
                dialog.accept()
            except BaseException as exc:
                errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(check)
        result = original_modal(dialog)
        review_results.append(result)
        return result

    monkeypatch.setattr(TransferReviewDialog, "ShowModal", reviewed)
    ui.start()
    pump(
        app,
        lambda: (
            errors
            or len(previews) == 2
            and not ui.preparing
            and ui.preview_dialog is None
            and not owner.busy
        ),
    )
    assert not errors, errors
    assert warned == previews and len(set(previews)) == 2
    assert review_results == [wx.ID_APPLY, wx.ID_CANCEL]
    assert service.review is None
    assert all(run.preview for run in state.read_on_worker(service.history))
    assert not state.read_on_worker(target.exists)
    assert wx.Window.FindFocus() == frame.transfers.table
    ui.start()
    pump(app, lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED)
    assert not errors and warned == previews and len(set(previews)) == 3
    assert review_results[-1] == wx.ID_YES
    assert (
        state.read_on_worker(
            lambda: (target / "nested" / "Übertragung.txt").read_bytes()
        )
        == b"real native preview"
    )
    assert not state.errors
    assert wx.Window.FindFocus() == frame.transfers.table
