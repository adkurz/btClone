"""English profile states and selectable details stay independent of history pages."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import wx
from history_helpers import seed_history
from test_native import app as app
from test_transfers import log_error, profile, run

from btclone.domain.models import Issue, Language
from btclone.domain.transfers import TransferKind, TransferMetrics, TransferState
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.transfer_store import TransferStore
from btclone.ui.frame import MainFrame
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_history import TransferHistory
from btclone.ui.transfer_text import detail_text, operation_text, run_state_text


@pytest.mark.native
def test_profile_keeps_saved_operation_while_job_uses_queued_settings(app, monkeypatch):
    saved = profile()
    started = run(
        profile=replace(saved, kind=TransferKind.SYNC),
        state=TransferState.RUNNING,
        preview=False,
    )
    completed = replace(started, state=TransferState.SUCCEEDED)
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    view = frame.transfers
    ui = MagicMock(view=view, history_view=frame.transfer_history, preparing=False)
    ui._ = view._
    ui.service.active.return_value = False
    ui.service.error_output.return_value = ((), False)
    ui.owner.remotes.config_id = saved.config_id
    history = TransferHistory(ui)
    show = MagicMock()
    monkeypatch.setattr("btclone.ui.transfer_history.show_details", show)
    try:
        view.render((saved,), ())
        view.select_profile(saved.profile_id)
        view.show_started(started)
        for record in (started, completed):
            if record == completed:
                view.render((saved,), (completed,))
            assert view.table.GetItemText(0, 1) == operation_text(saved.kind, view._)
            status = view.table.GetItemText(0, 2)
            assert status == run_state_text(record, view._, saved_profile=saved)
            assert operation_text(TransferKind.SYNC, view._) in status
            assert view.table.GetColumnWidth(2) >= view.table.GetTextExtent(status)[0]
            history.profile_details()
            details = show.call_args.args[2]
            assert details == detail_text(record, view._, saved_profile=saved)
            assert details != detail_text(record, view._)
        TransferController.selection_changed(ui)
        assert view.status.text == status
        following = run(profile=saved, state=TransferState.RUNNING, preview=False)
        view.show_started(following)
        assert view.table.GetItemText(0, 2) == run_state_text(following, view._)
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_old_profile_status_and_details_survive_paging(
    app, workspace, language, monkeypatch
):
    def load():
        store = TransferStore(workspace)
        p = profile()
        records = tuple(
            run(
                profile=replace(p, profile_id=str(uuid4()), name=state.value),
                state=state,
                preview=False,
                issue=Issue.TRANSFER_FAILED
                if state == TransferState.FAILED
                else Issue.NONE,
                metrics=TransferMetrics(bytes=1234),
            )
            for state in (
                TransferState.SUCCEEDED,
                TransferState.FAILED,
                TransferState.CANCELLED,
            )
        )
        records = tuple(
            log_error(r, "Failed to copy: 423 Locked")
            if r.state == TransferState.FAILED
            else r
            for r in records
        )
        never = replace(p, profile_id=str(uuid4()), name="No retained history")
        other = replace(p, profile_id=str(uuid4()), name="Frequent")
        for item in (*(r.profile for r in records), never, other):
            store.save(item)
        for r in records:
            store.record(r)
        seed_history(
            store,
            (
                run(profile=other, state=TransferState.SUCCEEDED, preview=False)
                for _ in range(198)
            ),
        )
        for _ in range(3):
            store.record(
                run(profile=other, state=TransferState.SUCCEEDED, preview=False)
            )
        newest = store.history()
        return (
            store.profiles(),
            newest,
            store.history(newest[-1].run_id),
            store.latest(),
            records,
            never,
        )

    # Disk operations precede GUI rendering and stay off the GUI thread.
    with ThreadPoolExecutor(max_workers=1) as worker:
        profiles, newest, older, latest, records, never = worker.submit(load).result(
            timeout=20
        )
    frame = MainFrame(Translation(language), language)
    view, history_view = frame.transfers, frame.transfer_history
    ui = SimpleNamespace(
        view=view,
        history_view=history_view,
        owner=SimpleNamespace(
            frame=frame,
            busy=False,
            closing=False,
            remotes=SimpleNamespace(ready=True, config_id=profiles[0].config_id),
        ),
        loaded=True,
        _=view._,
        reload=MagicMock(),
        enable=MagicMock(),
        service=SimpleNamespace(
            active=lambda: False, error_output=lambda _: ((), False)
        ),
        preparing=False,
    )
    history = TransferHistory(ui)
    errors = []
    original_show = wx.Dialog.ShowModal

    def show(dialog):
        def inspect():
            try:
                fields = [c for c in dialog.GetChildren() if isinstance(c, wx.TextCtrl)]
                assert len(fields) == 2  # Saved result and copyable technical details.
                for field in fields:
                    label = field.GetPrevSibling()
                    assert isinstance(label, wx.StaticText)
                    assert field.GetName() == label.GetLabel()
                    assert not field.IsEditable() and "423" in field.GetValue()
                    field.SelectAll()
                    assert field.GetStringSelection() == field.GetValue()
            except BaseException as exc:
                errors.append(exc)
            finally:
                dialog.EndModal(wx.ID_OK)

        wx.CallAfter(inspect)
        return original_show(dialog)

    monkeypatch.setattr(wx.Dialog, "ShowModal", show)
    try:
        frame.Show()
        frame.notebook.SetSelection(frame.notebook.FindPage(view))
        view.render(profiles, latest)
        history_view.render(newest)
        for r in records:
            row = view.rows.index(r.profile)
            assert view.table.GetItemText(row, 2) == run_state_text(r, view._)
            assert view.table.GetItemText(row, 3) != view._("Unknown")
        assert view.table.GetItemText(view.rows.index(never), 2) == view._(
            "No recorded run"
        )
        failed = records[1]
        row = view.rows.index(failed.profile)
        view.table.Select(row)
        view.table.Focus(row)
        view.table.SetFocus()
        app.Yield()
        for page in (older, newest):
            view.render(profiles, latest)
            history_view.render(page)
            TransferController.selection_changed(ui)
            assert view.selected() == failed.profile
            assert view.table.GetFocusedItem() == row
            assert view._("Failed / partial results possible") in view.status.text
        history.profile_details()
        assert not errors, errors
    finally:
        frame.Destroy()
        app.Yield()
