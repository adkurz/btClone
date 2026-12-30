"""Real native preview list, labels, async pages, renewal and explicit starts."""

from pathlib import Path
from types import SimpleNamespace

import pytest
import wx
from mnemonic_helpers import assert_unique_mnemonics, control_labels
from native_mount_helpers import UI_CASES, NativeMount
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import SizeUnit
from btclone.domain.transfer_preview import PreviewSide, PreviewType
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.preview_browser import PreviewBrowser
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_review_dialog import TransferReviewDialog

PAYLOAD = b"real native preview"
ITEM = "nested/Übertragung.txt"

# Warning button and expected result of the enclosing review dialog.
REFRESH = (wx.ID_YES, wx.ID_APPLY)
CANCEL = (wx.ID_CANCEL, wx.ID_CANCEL)
RUN_ANYWAY = (wx.ID_NO, wx.ID_YES)


def _prepare_profile(state: NativeMount, target: Path) -> TransferController:
    owner, frame = state.owner, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    frame.transfers.size_unit = SizeUnit.BYTES

    def prepare():
        source = state.backend / ITEM
        source.parent.mkdir()
        source.write_bytes(PAYLOAD)
        profile = TransferProfile.new(
            state.config.repository.active().config_id,
            "preview native",
            Endpoint(str(state.backend)),
            Endpoint(str(target)),
        )
        service.save(profile)

    state.read_on_worker(prepare)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    ui.next_poll = float("inf")
    ui.reload()
    pump(state.app, lambda: not owner.busy and ui.loaded)
    frame.transfers.table.Select(0)
    frame.transfers.table.SetFocus()
    return ui


def _check_controls(dialog: TransferReviewDialog) -> None:
    browser = dialog.browser
    assert dialog.GetDefaultItem() == dialog.cancel
    assert dialog.notebook.GetPrevSibling() == dialog.warning
    assert not dialog.warning.IsShown()
    assert not any(isinstance(child, wx.TextCtrl) for child in dialog.GetChildren())
    assert not browser.count.IsEditable() and not dialog.summary.IsEditable()
    assert browser.table.GetColumn(0).GetText() == dialog._("Name")
    assert browser.table.GetColumn(1).GetText() == dialog._("Changes on")
    assert browser.table.GetColumn(4).GetText() == dialog._("Size")
    for field, key in (
        (browser.search, "n"),
        (browser.action, "a"),
        (browser.kind, "t"),
        (browser.side, "o"),
        (browser.sort, "b"),
        (browser.direction, "e"),
        (browser.table, "p"),
        (browser.count, "h"),
    ):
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
            dialog.enqueue.GetLabel(),
            dialog.cancel.GetLabel(),
        ]
    )


def _check_incomplete_preview(dialog: TransferReviewDialog) -> None:
    dialog.browser.error = True
    dialog.update()
    assert dialog.warning.IsShown()
    assert not dialog.start.IsEnabled() and not dialog.enqueue.IsEnabled()
    dialog.accept(queue=True)
    assert dialog.IsModal()
    dialog.accept()
    assert dialog.IsModal()
    dialog.browser.error = False
    dialog.update()
    assert dialog.start.IsEnabled() and not dialog.warning.IsShown()


def _filter_files(dialog: TransferReviewDialog) -> None:
    dialog.key(SimpleNamespace(ControlDown=lambda: True, GetKeyCode=lambda: ord("F")))
    assert dialog.notebook.GetSelection() == 1
    browser = dialog.browser
    browser.search.ChangeValue("ÜBERTRAGUNG")
    browser.kind.SetSelection(browser.kinds.index(PreviewType.FILE))
    browser.side.SetSelection(browser.sides.index(PreviewSide.DESTINATION))
    browser.filter()
    dialog.update()
    assert not dialog.start.IsEnabled() and not dialog.enqueue.IsEnabled()


def _check_details(
    browser: PreviewBrowser, target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = browser.table
    table.Select(0)
    table.Focus(0)
    table.SetFocus()
    browser.selected()
    assert browser.details.IsEnabled()
    details, menus = [], []

    def capture(menu):
        menus.append(
            [(item.GetItemLabel(), item.IsEnabled()) for item in menu.GetMenuItems()]
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            "btclone.ui.preview_browser.show_details",
            lambda *args: details.append(args[-1]),
        )
        patch.setattr(table, "PopupMenu", capture)
        browser.show_details()
        assert len(details) == 1 and ITEM in details[0] and str(target) in details[0]
        browser.context(wx.ContextMenuEvent())
        rect = table.GetItemRect(0)
        position = table.ClientToScreen(wx.Point(rect.x + 3, rect.y + 3))
        browser.context(wx.ContextMenuEvent(pos=position))
    assert menus == [[(browser._("Item &details"), True)]] * 2


def _accept_older_preview(dialog: TransferReviewDialog) -> None:
    service = dialog.controller.service
    reviewed, prepared, timestamp = service.review
    service.review = reviewed, prepared, timestamp - 301
    dialog.update()
    assert dialog.start.IsEnabled() and not dialog.warning.IsShown()
    assert dialog.browser.table.GetItemText(0) == "Übertragung.txt"
    dialog.accept()


def _check_warning(warning: wx.MessageDialog) -> str:
    review = warning.GetParent()
    assert isinstance(review, TransferReviewDialog) and review.IsModal()
    assert not warning.GetMessageDialogStyle() & (wx.NO_DEFAULT | wx.CANCEL_DEFAULT)
    labels = warning.GetYesLabel(), warning.GetNoLabel(), warning.GetCancelLabel()
    assert labels == (
        review._("&Refresh preview"),
        review._("Run transfer &anyway"),
        review._("Cancel &transfer"),
    )
    assert_unique_mnemonics(labels)
    return review.run.run_id


def _show_review(dialog, show, monkeypatch, errors, inspect_target):
    """Wait for each real worker page inside the bounded modal event loop."""
    browser = dialog.browser

    def timeout():
        errors.append(AssertionError("Preview did not close after loading its pages"))
        dialog.EndModal(wx.ID_CANCEL)

    def when_ready(action):
        nonlocal timer
        try:
            if dialog.controller.owner.busy or not browser.ready:
                timer = wx.CallLater(30, when_ready, action)
                return
            dialog.update()
            assert dialog.start.IsEnabled()
            action()
        except BaseException as exc:
            errors.append(exc)
            if dialog.IsModal():
                dialog.EndModal(wx.ID_CANCEL)

    def initial_page():
        nonlocal timer
        if inspect_target is not None:
            _check_controls(dialog)
            _check_incomplete_preview(dialog)
        _filter_files(dialog)
        timer = wx.CallLater(30, when_ready, filtered_page)

    def filtered_page():
        table = browser.table
        assert table.GetItemCount() == 1
        assert table.GetItemText(0, 0) == "Übertragung.txt"
        assert table.GetItemText(0, 1) == dialog._("Destination")
        assert table.GetItemText(0, 4) == "19.00 Bytes"
        if inspect_target is not None:
            _check_details(browser, inspect_target, monkeypatch)
        _accept_older_preview(dialog)

    deadline = wx.CallLater(15000, timeout)
    timer = wx.CallLater(1, when_ready, initial_page)
    try:
        return show(dialog)
    finally:
        timer.Stop()
        deadline.Stop()


def _run_reviews(
    state: NativeMount,
    monkeypatch: pytest.MonkeyPatch,
    *choices: tuple[int, int],
    inspect_target: Path | None = None,
) -> list[str]:
    """Follow a single preview request through any refresh and its final choice."""
    ui = state.owner.transfers
    original_modal = TransferReviewDialog.ShowModal
    errors, previews, warned, results = [], [], [], []
    answers = (button for button, _ in choices)

    def choose(warning):
        warned.append(_check_warning(warning))
        assert warned == previews
        return next(answers)

    def reviewed(dialog):
        target = inspect_target if not previews else None
        previews.append(dialog.run.run_id)
        result = _show_review(dialog, original_modal, monkeypatch, errors, target)
        results.append(result)
        return result

    def finished():
        if errors or state.errors:
            return True
        if state.owner.busy or ui.preparing or ui.preview_dialog is not None:
            return False
        return len(results) >= len(choices)

    with monkeypatch.context() as patch:
        patch.setattr(wx.MessageDialog, "ShowModal", choose)
        patch.setattr(TransferReviewDialog, "ShowModal", reviewed)
        ui.start()
        pump(state.app, finished, timeout=25)
    if errors:
        raise errors[0]
    assert not state.errors
    assert warned == previews
    assert results == [expected for _, expected in choices]
    return previews


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_real_review_list_search_details_and_older_preview_choices(
    native_mount: NativeMount, monkeypatch: pytest.MonkeyPatch
):
    state = native_mount
    target = state.root / "preview-native-output"
    ui = _prepare_profile(state, target)

    # Refresh must open a new review. Cancelling it releases both dry runs.
    first, refreshed = _run_reviews(
        state, monkeypatch, REFRESH, CANCEL, inspect_target=target
    )
    assert first != refreshed
    assert ui.service.review is None
    history = state.read_on_worker(ui.service.history)
    assert [run.run_id for run in history] == [refreshed, first]
    assert all(run.preview for run in history)
    assert not state.read_on_worker(target.exists)

    # Only the explicit override may write the destination.
    (accepted,) = _run_reviews(state, monkeypatch, RUN_ANYWAY)
    assert accepted not in (first, refreshed)
    pump(
        state.app,
        lambda: (
            state.errors
            or (not state.owner.busy and ui.current.state == TransferState.SUCCEEDED)
        ),
    )
    assert not state.errors
    assert state.read_on_worker((target / ITEM).read_bytes) == PAYLOAD
