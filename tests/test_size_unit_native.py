"""Native size-unit preference drafts, immediate application and safe retries."""

import threading
from dataclasses import replace

import pytest
import wx
from test_native import app as app
from test_preferences_native import change, click, modal, persisted
from test_preferences_native import owner as owner
from test_transfers import run

from btclone.domain.models import Issue, Language, OperationError, SizeUnit
from btclone.domain.transfers import TransferMetrics, TransferState
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.transfer_metrics import byte_size

pytestmark = pytest.mark.native


@pytest.fixture(autouse=True)
def isolate_preferences_hotkey(workspace):
    """Keep a running btClone instance's shortcut out of the preferences draft."""
    store = SqliteSettings(workspace)
    store.save(replace(store.load(), toggle_window_hotkey="CTRL+SHIFT+ALT+F23"))


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_unit_choices_apply_immediately_and_cancel_preserves_last_save(app, owner):
    panel = owner.frame.transfers
    measured = run(
        preview=False,
        state=TransferState.RUNNING,
        metrics=TransferMetrics(bytes=1_234_567, total=2_000_000_000, speed=500_000),
    )
    # The profile's last result may lie outside the displayed history page.
    panel.render((measured.profile,), (measured,))
    panel.table.Select(0)
    panel.table.Focus(0)

    def edit():
        view = owner.frame.preferences_window
        children = list(view.panel.GetChildren())
        label = children[children.index(view.size_unit) - 1]
        assert isinstance(label, wx.StaticText)
        assert label.GetLabel() == owner._("&Size display unit")
        assert view.size_unit.GetItems() == [
            owner._("Standard (automatic)"),
            owner._("Bytes"),
            "KB",
            "MB",
            "GB",
        ]
        assert view.size_unit.GetSelection() == 0
        assert not view.apply.IsEnabled()
        # Each fixed choice and automatic mode share the same worker save path.
        for unit in (
            SizeUnit.BYTES,
            SizeUnit.KB,
            SizeUnit.MB,
            SizeUnit.GB,
            SizeUnit.AUTOMATIC,
        ):
            change(view.size_unit, list(SizeUnit).index(unit))
            assert view.apply.IsEnabled()
            click(view.apply)
            assert view.pending and not view.size_unit.IsEnabled()
            yield lambda: not view.pending
            assert view.dialog.IsModal() and not view.apply.IsEnabled()
            assert panel.size_unit == owner.service.settings.size_unit == unit
            assert (
                panel.latest_runs == (measured,)
                and not owner.frame.transfer_history.runs
            )
            assert [panel.table.GetItemText(0, i) for i in (3, 4, 5)] == [
                byte_size(1_234_567, panel.translation.language, unit),
                byte_size(2_000_000_000, panel.translation.language, unit),
                byte_size(500_000, panel.translation.language, unit) + "/s",
            ]
            assert panel.table.GetFirstSelected() == panel.table.GetFocusedItem() == 0
        change(view.size_unit, list(SizeUnit).index(SizeUnit.BYTES))
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, edit())
    assert persisted(owner, app).size_unit == SizeUnit.BYTES

    def reopen():
        view = owner.frame.preferences_window
        assert view.size_unit.GetSelection() == list(SizeUnit).index(SizeUnit.BYTES)
        assert not view.apply.IsEnabled()
        change(view.size_unit, list(SizeUnit).index(SizeUnit.GB))
        assert panel.size_unit == SizeUnit.BYTES
        click(view.cancel)
        yield lambda: True

    modal(owner, reopen())
    assert persisted(owner, app).size_unit == panel.size_unit == SizeUnit.BYTES


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_failed_unit_save_retains_draft_and_does_not_change_display(
    app, owner, monkeypatch
):
    original_save = owner.service.store.save
    worker_ids, errors = [], []

    def failed_save(settings):
        worker_ids.append(threading.get_ident())
        raise OperationError(Issue.STATE_STORAGE)

    monkeypatch.setattr(owner.service.store, "save", failed_save)
    monkeypatch.setattr(
        "btclone.ui.controller.show_error", lambda *args: errors.append(args)
    )

    def edit():
        view = owner.frame.preferences_window
        change(view.size_unit, list(SizeUnit).index(SizeUnit.MB))
        click(view.ok)
        yield lambda: not view.pending
        assert view.dialog.IsModal() and view.apply.IsEnabled()
        assert view.size_unit.GetSelection() == list(SizeUnit).index(SizeUnit.MB)
        assert view.size_unit.IsEnabled()
        assert (
            owner.service.settings.size_unit
            == owner.frame.transfers.size_unit
            == SizeUnit.AUTOMATIC
        )
        assert errors and errors[0][0] == view.dialog
        assert worker_ids and all(
            identity != threading.get_ident() for identity in worker_ids
        )
        monkeypatch.setattr(owner.service.store, "save", original_save)
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, edit())
    assert (
        persisted(owner, app).size_unit
        == owner.frame.transfers.size_unit
        == SizeUnit.MB
    )
