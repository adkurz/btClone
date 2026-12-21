"""Native English schedule editing, cancellation, labels, focus and worker dispatch."""

import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import wx
from mnemonic_helpers import assert_unique_mnemonics, control_labels
from native_label_helpers import assert_native_label
from native_mount_helpers import native_mount as native_mount
from test_native import pump
from test_scheduling import schedule as schedule

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, NotificationMode
from btclone.domain.scheduling import (
    Occurrence,
    OccurrenceState,
    Schedule,
    ScheduleState,
    Trigger,
)
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.schedule_dialog import ScheduleDialog, state_text, trigger_information
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_schedule_form_native_labels_validation_cancel_and_pending(schedule, language):
    schedule = replace(
        schedule, next_at=datetime(2026, 10, 28, 9, tzinfo=UTC).isoformat()
    )
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    native_locale = wx.Locale(wx.LANGUAGE_ENGLISH)
    frame = wx.Frame(None)
    translation = Translation(language)
    frame.Show()
    submissions = []
    second = replace(
        schedule.profile,
        profile_id="00000000-0000-4000-8000-000000000001",
        name="predecessor",
    )
    occurrence = Occurrence(
        schedule.schedule_id,
        "schedule-event",
        schedule.next_at,
        OccurrenceState.SUCCEEDED,
        schedule.profile.profile_id,
    )
    unrelated = replace(
        occurrence, schedule_id=second.profile_id, run_id=second.profile_id
    )
    dialog = ScheduleDialog(
        frame,
        translation,
        schedule,
        (schedule.profile, second),
        (occurrence, unrelated),
        lambda value, dialog: submissions.append(value),
    )
    try:
        dialog.Show()
        app.Yield()
        assert native_locale.IsOk()
        assert_unique_mnemonics(control_labels(dialog))
        assert dialog.enabled.GetValue()
        for control in (
            dialog.trigger,
            dialog.interval,
            dialog.wall,
            dialog.after,
            dialog.profile_details,
            dialog.saved_status,
            dialog.history,
        ):
            assert_native_label(control)
        assert dialog.notebook.GetSelection() == 0
        assert dialog.saved_status.IsShownOnScreen()
        assert not dialog.saved_status.IsEditable()
        due = translation.time(datetime.fromisoformat(schedule.next_at))
        assert due in dialog.saved_status.GetValue()
        assert not dialog.profile_details.IsShownOnScreen()
        assert not dialog.history.IsShownOnScreen()
        assert [
            child
            for child in dialog.panel.GetChildren()
            if isinstance(child, wx.CheckBox)
        ] == [dialog.enabled]
        dialog.trigger.SetSelection(list(Trigger).index(Trigger.DAILY))
        dialog.update()
        dialog.wall.SetValue("02:15")
        dialog.notebook.SetSelection(1)
        assert dialog.profile_details.IsShownOnScreen()
        assert not dialog.profile_details.IsEditable()
        assert schedule.profile.source.path in dialog.profile_details.GetValue()
        assert schedule.profile.destination.path in dialog.profile_details.GetValue()
        dialog.notebook.SetSelection(2)
        assert dialog.history.IsShownOnScreen()
        assert not dialog.history.IsEditable()
        dialog.history.SelectAll()
        history_text = dialog.history.GetStringSelection()
        assert (
            occurrence.run_id in history_text and unrelated.run_id not in history_text
        )
        dialog.notebook.SetSelection(0)
        assert dialog.wall.GetValue() == "02:15" and dialog.enabled.GetValue()
        dialog.wall.SetValue("25:00")
        dialog.notebook.SetSelection(2)
        dialog.save()
        assert not submissions and dialog.status.text
        assert dialog.notebook.GetSelection() == 0
        dialog.wall.SetValue("02:30")
        dialog.save()
        assert len(submissions) == 1
        assert submissions[0].state == ScheduleState.ENABLED
        assert submissions[0].local_time == "02:30"
        assert dialog.pending and not dialog.enabled.IsEnabled()
        dialog.cancel()
        assert dialog.pending
    finally:
        dialog.Destroy()
        frame.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("trigger", list(Trigger))
def test_schedule_shows_only_selected_trigger_fields(schedule, language, trigger):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    preceding = replace(
        schedule.profile, profile_id="00000000-0000-4000-8000-000000000001"
    )
    original = replace(
        schedule,
        trigger=trigger,
        after_profile=preceding.profile_id,
    )
    submissions = []
    translation = Translation(language)
    dialog = ScheduleDialog(
        parent,
        translation,
        original,
        (schedule.profile, preceding),
        (),
        lambda *args: submissions.append(args),
    )

    def assert_information(selected):
        assert dialog.timing.IsShownOnScreen()
        text = " ".join(dialog.timing.GetLabel().split())
        assert text == trigger_information(selected, translation.gettext)
        for candidate, control in (
            (Trigger.INTERVAL, dialog.interval),
            (Trigger.DAILY, dialog.wall),
            (Trigger.SUCCESS, dialog.after),
        ):
            assert control.IsShownOnScreen() == (candidate == selected)
            assert dialog.trigger_labels[control].IsShownOnScreen() == (
                candidate == selected
            )

    try:
        dialog.Show()
        app.Yield()
        assert_information(trigger)
        siblings = list(dialog.panel.GetChildren())
        assert siblings[siblings.index(dialog.enabled) + 1] == dialog.execution
        assert dialog.execution.IsShownOnScreen()
        dialog.trigger.SetFocus()
        app.Yield()
        # Exercise the native event bindings, not just the update method.
        for selected in Trigger:
            dialog.trigger.SetSelection(list(Trigger).index(selected))
            event = wx.CommandEvent(wx.EVT_CHOICE.typeId, dialog.trigger.GetId())
            dialog.trigger.GetEventHandler().ProcessEvent(event)
            assert_information(selected)
        assert not submissions and dialog.original == original
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_missing_predecessor_is_not_replaced_by_first_available_profile(
    schedule, language
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    missing = "00000000-0000-4000-8000-000000000002"
    available = replace(
        schedule.profile, profile_id="00000000-0000-4000-8000-000000000003"
    )
    original = replace(schedule, trigger=Trigger.SUCCESS, after_profile=missing)
    submissions = []
    dialog = ScheduleDialog(
        parent,
        Translation(language),
        original,
        (schedule.profile, available),
        (),
        lambda *args: submissions.append(args),
    )
    try:
        dialog.Show()
        app.Yield()
        assert dialog.after.GetSelection() == wx.NOT_FOUND
        dialog.save()
        assert not submissions and dialog.status.text and not dialog.pending
        dialog.wall.SetValue("invalid edited time")
        dialog.trigger.SetSelection(list(Trigger).index(Trigger.LOGIN))
        dialog.update()
        dialog.save()
        assert len(submissions) == 1
        login = submissions.pop()[0]
        assert login.trigger == Trigger.LOGIN
        assert login.after_profile == missing
        assert login.local_time == original.local_time
        dialog.failed(Issue.SCHEDULE_CHANGED)
        dialog.enabled.SetValue(False)
        dialog.save()
        assert dialog.pending and len(submissions) == 1
        disabled = submissions[0][0]
        assert disabled.state == ScheduleState.DISABLED
        assert disabled.after_profile == missing
        assert disabled.local_time == original.local_time
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize(
    "source,mode,language",
    [
        (
            ConfigSourceMode.EXPLICIT_PATH,
            ConfigProtectionMode.PLAINTEXT,
            Language.ENGLISH,
        ),
        (
            ConfigSourceMode.MANAGED_PRIVATE,
            ConfigProtectionMode.ENCRYPTED,
            Language.ENGLISH,
        ),
    ],
)
def test_real_native_worker_schedule_copy_and_visible_status(native_mount, monkeypatch):
    state = native_mount
    gui_thread = threading.get_ident()

    def setup():
        service = TransferService(state.config)
        scheduler = Scheduler(service)
        source, destination = (
            state.root / "schedule-source",
            state.root / "schedule-target",
        )
        source.mkdir()
        (source / "payload.txt").write_bytes(b"native scheduler exact bytes")
        binding = state.config.verified_active()
        profile = TransferProfile.new(
            binding.config_id,
            "native schedule",
            Endpoint(str(source)),
            Endpoint(str(destination)),
        )
        service.save(profile)
        schedule = Schedule(
            profile,
            binding.source,
            binding.path,
            binding.cwd,
            binding.location_context,
            state=ScheduleState.ENABLED,
        )
        scheduler.save(schedule, datetime.now(UTC) - timedelta(hours=2))
        original = scheduler.tick

        def checked(*args, **kwargs):
            assert threading.get_ident() != gui_thread
            return original(*args, **kwargs)

        monkeypatch.setattr(scheduler, "tick", checked)
        return service, scheduler, destination

    service, scheduler, destination = state.read_on_worker(setup)
    state.owner.transfers = ui = TransferController(state.owner, service, scheduler)
    state.owner.service.settings = replace(
        state.owner.service.settings, notifications=NotificationMode.QUIET
    )
    frame = state.owner.frame
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    frame.transfers.table.SetFocus()
    pump(state.app, lambda: len(frame.transfers.rows) == 1)
    pump(state.app, lambda: scheduler.current is not None, timeout=20)
    pump(
        state.app,
        lambda: (
            scheduler.current is None
            and ui.current is not None
            and ui.current.state == TransferState.SUCCEEDED
        ),
        timeout=45,
    )
    payload, history = state.read_on_worker(
        lambda: ((destination / "payload.txt").read_bytes(), scheduler.store.history())
    )
    assert payload == b"native scheduler exact bytes"
    assert history[0].state.value == "succeeded" and not state.errors
    assert frame.transfers.table.GetColumnCount() == 8
    edit_name = "edited scheduled transfer"
    edit_modal = TransferForm.ShowModal

    def edit(dialog):
        dialog.fields["name"].ChangeValue(edit_name)
        wx.CallAfter(dialog.save)
        return edit_modal(dialog)

    monkeypatch.setattr(TransferForm, "ShowModal", edit)
    frame.transfers.table.Select(0)
    frame.transfers.table.Focus(0)
    ui.edit()
    pump(
        state.app,
        lambda: (
            frame.transfers.rows[0].name == edit_name
            and frame.transfers.table.GetItemText(0, 7)
            == state_text(ScheduleState.PAUSED, frame.transfers._)
        ),
    )
    edited = frame.transfers.rows[0]
    # A scheduler poll can start as the edited row becomes visible. Let it
    # finish and hold further polls while checking the idle menu actions.
    ui.next_poll = float("inf")
    pump(state.app, lambda: not state.owner.busy)
    # Selection and both menu surfaces use the same real schedule handler.
    frame.transfers.table.Select(0)
    frame.transfers.table.Focus(0)
    ui.enable()
    assert ui.availability()["schedule"]
    # Source failure must not prevent revoking a saved schedule through the
    # actual dialog and worker, in either protection mode.
    state.read_on_worker(
        lambda: Path(state.config.repository.active().path).rename(
            Path(state.config.repository.active().path).with_suffix(".retained")
        )
    )
    state.owner.remotes.ready = False
    pump(state.app, lambda: not state.owner.busy)
    ui.enable()
    assert ui.availability()["schedule"]
    original_modal = ScheduleDialog.ShowModal
    closed = []
    opened = []
    save_requests = []

    def modal(dialog):
        opened.append(
            (
                dialog.original.state,
                dialog.original.issue,
                dialog.original.profile,
                dialog.enabled.GetValue(),
            )
        )

        def disable():
            save_requests.append(
                (state.owner.busy, state.owner.background, state.owner.results.qsize())
            )
            dialog.enabled.SetValue(False)
            dialog.save()

        wx.CallAfter(disable)
        result = original_modal(dialog)
        closed.append(result)
        return result

    monkeypatch.setattr(ScheduleDialog, "ShowModal", modal)
    before_open = (state.owner.busy, state.owner.background, ui.loaded)
    ui.scheduling.open()
    try:
        pump(state.app, lambda: bool(closed))
    except AssertionError as exc:
        dialogs = [
            {
                "title": window.GetTitle(),
                "modal": window.IsModal(),
                "shown": window.IsShown(),
                "pending": getattr(window, "pending", None),
            }
            for window in wx.GetTopLevelWindows()
            if isinstance(window, wx.Dialog)
        ]
        raise AssertionError(
            {
                "closed": closed,
                "save_requests": save_requests,
                "before_open": before_open,
                "busy": state.owner.busy,
                "background": state.owner.background,
                "results": state.owner.results.qsize(),
                "after_background": bool(state.owner.after_background),
                "editor_owned": ui.scheduling.opened,
                "loaded": ui.loaded,
                "recovery": (ui.recovery.attempted, ui.recovery.pending),
                "errors": state.errors,
                "dialogs": dialogs,
            }
        ) from exc
    assert closed == [wx.ID_OK] and not state.errors
    assert opened == [
        (ScheduleState.PAUSED, Issue.SCHEDULE_PROFILE_CHANGED, edited, False)
    ]
    assert (
        state.read_on_worker(lambda: scheduler.store.schedules()[0].state)
        == ScheduleState.DISABLED
    )
    ui.next_poll = 0
    pump(
        state.app,
        lambda: (
            frame.transfers.table.GetItemText(0, 7) == frame.transfers._("Disabled")
        ),
    )
