"""Native manual queue commands and reviewed temporary transfers with real rclone."""

import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
import wx
from native_context_helpers import context_command
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from native_setup_helpers import click
from test_native import pump
from test_preferences_native import change, modal

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.models import (
    Issue,
    NotificationMode,
    OperationError,
    QueuePreferences,
)
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState, Trigger
from btclone.domain.transfer_queue import QueueState
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review_dialog import TransferReviewDialog


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES[:1])
def test_queue_preferences_ok_cancel_and_reopen(native_mount, source, mode, language):
    state = native_mount
    owner, frame = state.owner, state.owner.frame
    shortcut = "CTRL+SHIFT+ALT+F23"

    def setup():
        saved = owner.service.desktop(
            language,
            False,
            shortcut,
            queue_preferences=QueuePreferences(pause_on_error=True),
        )
        service = TransferService(
            state.config, queue_preferences=saved.queue_preferences
        )
        service.queue.change("pause", enabled=True)
        return service

    service = state.read_on_worker(setup)
    assert owner.desktop.hotkey.prepare(shortcut)
    owner.desktop.hotkey.commit()
    owner.transfers = ui = TransferController(owner, service)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
    ui.reload()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    initial = service.queue.snapshot

    def edit():
        view = frame.preferences_window
        view.notebook.SetSelection(view.notebook.FindPage(view.transfers))
        assert view.pause_on_error.GetParent() == view.transfers
        assert view.auto_resume.GetParent() == view.transfers
        assert (
            view.queue_values() == QueuePreferences(True, False) and not view.changed()
        )
        change(view.pause_on_error, False)
        assert view.changed()
        change(view.auto_resume, True)
        assert service.queue.preferences == QueuePreferences(True, False)
        click(view.ok)
        assert view.pending and not view.auto_resume.IsEnabled()
        yield lambda: frame.preferences_window is None

    modal(owner, edit())
    assert frame.transfer_queue.snapshot == initial
    assert service.queue.preferences == QueuePreferences(False, True)

    def discard():
        view = frame.preferences_window
        change(view.auto_resume, False)
        click(view.cancel)
        yield lambda: frame.preferences_window is None

    modal(owner, discard())
    assert service.queue.preferences == QueuePreferences(False, True)
    assert state.read_on_worker(service.queue.store.load) == initial
    assert state.read_on_worker(
        owner.service.store.load
    ).queue_preferences == QueuePreferences(False, True)

    def reopen():
        view = frame.preferences_window
        assert view.queue_values() == QueuePreferences(False, True)
        change(view.pause_on_error, True)
        view.bandwidth.SetValue("2000")
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, reopen())
    saved = state.read_on_worker(owner.service.store.load)
    assert (
        saved.queue_preferences
        == service.queue.preferences
        == QueuePreferences(True, True)
    )
    assert state.read_on_worker(service.queue.store.load) == initial
    assert service.queue.limits.bandwidth == 2000
    ui.queue.change("pause", enabled=False)
    pump(state.app, lambda: not ui.queue.pending and not owner.busy)
    assert not state.read_on_worker(service.queue.store.load).paused


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_queue_review_and_serial_execution(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app = state.owner, state.app
    frame = owner.frame
    first, second = state.root / "profile-copy", state.root / "draft-copy"

    def setup():
        service = TransferService(state.config)
        (state.backend / "data.txt").write_bytes(b"queue")
        profile = TransferProfile.new(
            state.config.verified_active().config_id,
            "saved",
            Endpoint(str(state.backend)),
            Endpoint(str(first)),
        )
        service.save(profile)
        return service

    service = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service)
    queue = ui.queue
    view = frame.transfer_queue
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    assert not view.rows and not view.pause.IsEnabled()
    queue.change("pause", enabled=True)
    assert not queue.pending
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_NO)
    original = TransferForm.ShowModal

    def edit(dialog):
        def save():
            dialog.fields["source"].ChangeValue(str(state.backend))
            dialog.fields["destination"].ChangeValue(str(second))
            dialog.defer.SetValue(True)
            dialog.save()

        wx.CallAfter(save)
        return original(dialog)

    monkeypatch.setattr(TransferForm, "ShowModal", edit)
    ui.create_temporary()
    pump(app, lambda: len(view.rows) == 1 and not owner.busy, timeout=20)
    assert view.pause.IsEnabled()
    click(view.pause)
    pump(app, lambda: view.snapshot.paused and not owner.busy)
    context_command(monkeypatch, ui.view.table, ui.captions["enqueue"])
    pump(app, lambda: len(view.snapshot.entries) == 2 and not owner.busy, timeout=20)
    frame.notebook.SetSelection(frame.notebook.FindPage(view))
    table = view.table
    table.Select(0)
    table.Focus(0)
    draft = view.selected()
    assert draft.temporary and draft.state == QueueState.REVIEW
    assert not service.active() and not state.read_on_worker(service.history)
    context_command(monkeypatch, table, queue.captions["last"])
    pump(app, lambda: table.GetFirstSelected() == 1 and not owner.busy)
    assert view.selected() == draft
    context_command(monkeypatch, table, queue.captions["first"])
    pump(app, lambda: table.GetFirstSelected() == 0 and not owner.busy)
    assert view.selected() == draft
    original_review = TransferReviewDialog.ShowModal
    failures = []

    def review(dialog):
        deadline = time.monotonic() + 15

        def approve():
            if time.monotonic() > deadline:
                failures.append("preview unavailable")
                dialog.EndModal(wx.ID_CANCEL)
            elif owner.busy or not dialog.valid() or not dialog.enqueue.IsEnabled():
                wx.CallLater(25, approve)
            elif dialog.start.IsShown() == dialog.run.temporary:
                failures.append("unexpected queue actions")
                dialog.EndModal(wx.ID_CANCEL)
            else:
                click(dialog.enqueue)

        wx.CallAfter(approve)
        return original_review(dialog)

    monkeypatch.setattr(TransferReviewDialog, "ShowModal", review)
    context_command(monkeypatch, table, queue.captions["review"])
    assert not failures
    pump(app, lambda: not owner.busy and view.selected().state == QueueState.WAITING)
    assert service.review is None
    context_command(monkeypatch, table, queue.captions["hold"])
    pump(app, lambda: not owner.busy and view.selected().state == QueueState.HELD)
    assert not first.exists() and not second.exists()
    click(view.pause)
    pump(app, lambda: not owner.busy and len(view.snapshot.entries) == 1, timeout=30)
    assert (first / "data.txt").read_bytes() == b"queue" and not second.exists()
    context_command(monkeypatch, table, queue.captions["release"])
    pump(app, lambda: not owner.busy and not view.snapshot.entries, timeout=30)
    assert (second / "data.txt").read_bytes() == b"queue"
    history = state.read_on_worker(service.history)
    assert [r.temporary for r in history] == [True, False]
    assert all(r.state == TransferState.SUCCEEDED for r in history)
    assert not view.pause.IsEnabled()
    ui.create_temporary()
    pump(app, lambda: len(view.rows) == 1 and not owner.busy, timeout=20)
    click(view.pause)
    pump(app, lambda: view.snapshot.paused and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    context_command(monkeypatch, ui.view.table, ui.captions["start"])
    assert not failures
    pump(app, lambda: len(view.snapshot.entries) == 2 and not owner.busy)
    saved = view.snapshot.entries[1]
    assert saved.profile == ui.view.selected() and not saved.temporary
    assert saved.state == QueueState.WAITING and view.snapshot.paused
    assert not service.active() and service.review is None
    answers = iter([wx.ID_CANCEL, wx.ID_YES, wx.ID_NO])
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: next(answers))
    assert not ui.exit.request() and not ui.scheduling.launch_paused
    assert ui.exit.request() and ui.scheduling.launch_paused
    ui.exit.release()
    assert not ui.exit.request()
    monkeypatch.setattr(owner.desktop, "exit", lambda: None)
    pump(app, lambda: not owner.busy and not view.snapshot.entries)
    assert not state.read_on_worker(service.queue.store.load).entries
    ui.exit.release()
    assert view.snapshot.paused and view.pause.IsEnabled()
    click(view.pause)
    pump(app, lambda: not owner.busy and not view.snapshot.paused)
    assert not view.pause.IsEnabled()
    assert not state.errors


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_queue_tray_batch_and_history(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app = state.owner, state.app
    frame = owner.frame

    def setup():
        service = TransferService(state.config)
        binding = state.config.verified_active()
        (state.backend / "data.txt").write_bytes(b"batch copy")
        for name in ("Zulu", "Alpha"):
            profile = TransferProfile.new(
                binding.config_id,
                name,
                Endpoint(str(state.backend)),
                Endpoint(str(state.root / name)),
            )
            service.save(profile)
        scheduler = Scheduler(service)
        schedule = Schedule(
            profile,
            binding.source,
            binding.path,
            binding.cwd,
            binding.location_context,
            state=ScheduleState.ENABLED,
        )
        scheduler.save(schedule, datetime.now(UTC) - timedelta(hours=2))
        service.queue.change("pause", enabled=True)
        return service, scheduler, schedule

    service, scheduler, schedule = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    view = frame.transfer_queue
    tray = owner.desktop.tray
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy and len(view.snapshot.entries) == 1)
    assert view.snapshot.paused and not (state.root / "Alpha").exists()
    assert view.table.GetItemText(0, 7) == view.trigger_text(
        view.selected() or view.snapshot.entries[0]
    )
    assert schedule.profile.name not in tray._tooltip_text()
    assert owner._("Queue paused") in tray._tooltip_text()

    def invoke(label, *, enabled=True):
        menu = tray.CreatePopupMenu()
        try:
            item = next(i for i in menu.GetMenuItems() if i.GetItemLabel() == label)
            assert item.IsEnabled() is enabled
            if not enabled:
                return
            assert menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))
        finally:
            menu.Destroy()
        app.Yield()

    invoke(owner._("Show &queue"))
    assert frame.notebook.GetCurrentPage() == view
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    table = ui.view.table
    table.Select(1)
    table.Select(0)
    table.Focus(0)
    assert ui.availability()["enqueue"] and not ui.availability()["delete"]
    assert ui.view.selected() is None
    ui.reload()
    pump(app, lambda: not owner.busy)
    assert table.GetSelectedItemCount() == 2
    actions = ("run_now", "enqueue", "start")
    items = []

    def capture(menu):
        items.extend(
            (i.GetItemLabel(), i.IsEnabled())
            for i in menu.GetMenuItems()
            if not i.IsSeparator()
        )

    with monkeypatch.context() as patch:
        patch.setattr(table, "PopupMenu", capture)
        event = wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId())
        event.SetEventObject(table)
        ui.context(event)
    assert items[:3] == [(ui.captions[key], key == "enqueue") for key in actions]
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_NO)
    context_command(monkeypatch, table, ui.captions["enqueue"])
    pump(app, lambda: not owner.busy and len(view.snapshot.entries) == 3)
    assert [job.profile.name for job in view.snapshot.manual] == ["Alpha", "Zulu"]
    assert not service.active()
    state.read_on_worker(
        lambda: scheduler.save(replace(schedule, state=ScheduleState.DISABLED))
    )
    ui.reload()
    pump(app, lambda: not owner.busy and len(view.snapshot.entries) == 2)
    invoke(owner._("Resume queue"))
    pump(app, lambda: not owner.busy and not view.snapshot.entries, timeout=45)
    for name in ("Alpha", "Zulu"):
        assert (state.root / name / "data.txt").read_bytes() == b"batch copy"
    assert not state.read_on_worker(scheduler.store.history)
    invoke(owner._("Pause queue"), enabled=False)
    history = ui.history_view
    frame.notebook.SetSelection(frame.notebook.FindPage(history))
    history.table.Select(1)
    history.table.Focus(1)
    chosen = history.selected_run()
    ui.queue.add(chosen.profile, draft=True)
    pump(app, lambda: not owner.busy and len(view.rows) == 1)
    invoke(owner._("Pause queue"))
    pump(app, lambda: not owner.busy and view.snapshot.paused)
    ui.queue.change("remove", view.snapshot.entries[0])
    pump(app, lambda: not owner.busy and not view.rows)
    context_command(monkeypatch, history.table, owner._("Add to &queue again"))
    pump(app, lambda: not owner.busy and len(view.snapshot.entries) == 1)
    assert view.snapshot.entries[0].profile == chosen.profile
    assert view.snapshot.entries[0].entry_id != chosen.run_id
    assert not state.errors


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES[:1])
def test_resume_skips_failed_claim_after_storage_recovers(native_mount, monkeypatch):
    state = native_mount
    owner, app = state.owner, state.app
    view = owner.frame.transfer_queue
    skipped, target = state.root / "skipped", state.root / "copied"

    def setup():
        service = TransferService(state.config)
        binding = state.config.verified_active()
        (state.backend / "data.txt").write_bytes(b"next job")
        for path in (skipped, target):
            profile = TransferProfile.new(
                binding.config_id,
                path.name,
                Endpoint(str(state.backend)),
                Endpoint(str(path)),
            )
            service.save(profile)
            service.queue.add(profile, binding)
        return service, Scheduler(service)

    service, scheduler = state.read_on_worker(setup, timeout=20)
    first, second = service.queue.snapshot.entries
    record, save = service.store.record, service.queue.store.save

    def fail_intent(run):
        if run.run_id == first.entry_id:
            raise OperationError(Issue.STATE_STORAGE)
        return record(run)

    def fail_cleanup(previous, updated):
        if previous.running and not updated.running:
            monkeypatch.setattr(service.queue.store, "save", save)
            raise OperationError(Issue.STATE_STORAGE)
        return save(previous, updated)

    monkeypatch.setattr(service.store, "record", fail_intent)
    monkeypatch.setattr(service.queue.store, "save", fail_cleanup)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    owner.frame.notebook.SetSelection(owner.frame.notebook.FindPage(view))
    ui.reload()
    pump(
        app,
        lambda: ui.queue.storage_error and ui.loaded and not owner.busy,
        timeout=25,
    )
    assert state.errors == [Issue.STATE_STORAGE]
    state.errors.clear()
    blocked, waiting = view.rows
    assert blocked.entry_id == first.entry_id and blocked.state == QueueState.BLOCKED
    assert waiting == second and view.snapshot.paused and view.pause.IsEnabled()
    assert not service.active() and not target.exists()
    click(view.pause)
    pump(app, lambda: view.rows == (blocked,) and not owner.busy, timeout=25)
    assert not ui.queue.storage_error and not skipped.exists()
    assert (target / "data.txt").read_bytes() == b"next job"
    (completed,) = state.read_on_worker(service.history)
    assert (
        completed.run_id == second.entry_id
        and completed.state == TransferState.SUCCEEDED
    )
    assert view.snapshot.results.failed == view.snapshot.results.succeeded == 1
    ui.queue.change("remove", blocked)
    pump(app, lambda: not view.rows and not owner.busy)
    assert not state.errors


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_storage_pause_defers_follow_up_until_resume(native_mount, monkeypatch):
    state = native_mount
    owner, app = state.owner, state.app
    view = owner.frame.transfer_queue
    owner.service.settings = replace(
        owner.service.settings, notifications=NotificationMode.QUIET
    )
    target = state.root / "follow-up"

    def setup():
        service = TransferService(state.config)
        scheduler = Scheduler(service)
        binding = state.config.verified_active()
        (state.backend / "data.txt").write_bytes(b"scheduled payload")
        first = TransferProfile.new(
            binding.config_id,
            "First",
            Endpoint(str(state.backend)),
            Endpoint(str(state.root / "first")),
        )
        second = TransferProfile.new(
            binding.config_id, "Second", first.destination, Endpoint(str(target))
        )
        service.save(first)
        service.save(second)
        scheduler.save(
            Schedule(
                second,
                binding.source,
                binding.path,
                binding.cwd,
                binding.location_context,
                trigger=Trigger.SUCCESS,
                after_profile=first.profile_id,
                state=ScheduleState.ENABLED,
            )
        )
        return service, scheduler, service.start(first.profile_id)

    service, scheduler, first = state.read_on_worker(setup, timeout=20)
    record = service.store.record
    failed = False

    def fail_once(run):
        nonlocal failed
        if not failed and run.state == TransferState.SUCCEEDED:
            failed = True
            raise OperationError(Issue.STATE_STORAGE)
        return record(run)

    monkeypatch.setattr(service.store, "record", fail_once)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    ui.started(first)
    owner.frame.notebook.SetSelection(owner.frame.notebook.FindPage(view))
    try:
        pump(
            app,
            lambda: ui.queue.storage_error and ui.loaded and not owner.busy,
            timeout=25,
        )
        assert view.snapshot.paused and view.pause.IsEnabled()
        assert not service.active() and not scheduler.claims
        (pending,) = view.snapshot.entries
        assert (
            pending.trigger == Trigger.SUCCESS and pending.state == QueueState.WAITING
        )

        def verify_pending():
            assert scheduler.store.schedules()[0].event_run == first.run_id
            assert not scheduler.store.history() and not target.exists()

        state.read_on_worker(verify_pending)
        click(view.pause)
        pump(
            app,
            lambda: not ui.queue.storage_error and not view.rows and not owner.busy,
            timeout=25,
        )
        (occurrence,) = state.read_on_worker(scheduler.store.history)
        assert occurrence.state == OccurrenceState.SUCCEEDED
        assert occurrence.key == "event:" + first.run_id
        assert (
            state.read_on_worker((target / "data.txt").read_bytes)
            == b"scheduled payload"
        )
        assert len(state.read_on_worker(service.history)) == 2
        assert not state.errors
    finally:
        if service.active():
            ui.scheduling.pause()
            service.cancel.set()
            pump(app, lambda: not service.active() and not owner.busy, timeout=15)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES[:1])
def test_parallel_list_progress_and_targeted_cancel(
    native_mount, monkeypatch, source, mode, language
):
    from btclone.domain.models import TransferLimits

    state = native_mount
    owner, app = state.owner, state.app
    view = owner.frame.transfer_queue

    def setup():
        service = TransferService(state.config)
        binding = state.config.verified_active()
        service.queue.configure(TransferLimits(2, 262144))
        (state.backend / "large.bin").write_bytes(b"x" * 8000000)
        for name in ("first", "second"):
            profile = TransferProfile.new(
                binding.config_id,
                name,
                Endpoint(str(state.backend)),
                Endpoint(str(state.root / name)),
            )
            service.save(profile)
            service.queue.add(profile, binding)
        return service, Scheduler(service)

    service, scheduler = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    owner.frame.notebook.SetSelection(owner.frame.notebook.FindPage(view))
    ui.reload()
    try:
        pump(
            app,
            lambda: (
                len(view.runs) == 2
                and all(r.metrics.bytes for r in view.runs.values())
                and not owner.busy
            ),
            timeout=35,
        )
        first, second = view.snapshot.active_entries
        assert all(view.table.GetItemText(i, 4) for i in range(2))
        assert not ui.availability()["cancel"]
        table = view.table
        table.Select(0)
        table.Focus(0)
        prompts = []

        def answer(dialog):
            assert dialog.GetMessageDialogStyle() & wx.NO_DEFAULT
            prompts.append(dialog.GetMessage())
            return wx.ID_NO if len(prompts) == 1 else wx.ID_YES

        monkeypatch.setattr(wx.MessageDialog, "ShowModal", answer)
        context_command(monkeypatch, table, ui.queue.captions["cancel"])
        assert len(prompts) == 1 and first.profile.name in prompts[0]
        assert not service.cancel.is_set() and not service.pool.cancelling(
            first.entry_id
        )
        context_command(monkeypatch, table, ui.queue.captions["cancel"])
        pump(app, lambda: len(view.runs) == 1 and not owner.busy, timeout=15)
        assert tuple(view.runs) == (second.entry_id,)
        assert view.runs[second.entry_id].state == TransferState.RUNNING
        ui.queue.invoke("cancel", first)
        assert len(prompts) == 2
        assert not service.pool.cancelling(second.entry_id)
        ui.queue.invoke("cancel", second)
        assert len(prompts) == 3 and second.profile.name in prompts[-1]
        pump(app, lambda: not view.snapshot.entries and not owner.busy, timeout=15)
        assert [r.state for r in state.read_on_worker(service.history)] == [
            TransferState.CANCELLED
        ] * 2
        assert not state.errors
    finally:
        if service.active():
            ui.scheduling.pause()
            service.cancel.set()
            pump(app, lambda: not service.active() and not owner.busy, timeout=15)
