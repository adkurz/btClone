"""Native EN/DE schedule editing, cancellation, labels, focus and worker dispatch."""

import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import wx
from mnemonic_helpers import assert_unique_mnemonics, control_labels
from native_mount_helpers import native_mount as native_mount
from test_native import pump
from test_scheduling import schedule as schedule

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language, NotificationMode
from btclone.domain.scheduling import Schedule, ScheduleState, Trigger
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.schedule_dialog import ScheduleDialog
from btclone.ui.transfer_controller import TransferController


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_schedule_form_native_labels_validation_cancel_and_pending(schedule, language):
    schedule = replace(
        schedule, next_at=datetime(2026, 10, 28, 9, tzinfo=UTC).isoformat()
    )
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    native_locale = wx.Locale(
        wx.LANGUAGE_GERMAN if language == Language.GERMAN else wx.LANGUAGE_ENGLISH
    )
    frame = wx.Frame(None)
    translation = Translation(language)
    frame.Show()
    submissions = []
    second = replace(
        schedule.profile,
        profile_id="00000000-0000-4000-8000-000000000001",
        name="predecessor",
    )
    dialog = ScheduleDialog(
        frame,
        translation,
        schedule,
        (schedule.profile, second),
        (),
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
            dialog.rules,
            dialog.history,
        ):
            siblings = list(control.GetParent().GetChildren())
            assert isinstance(siblings[siblings.index(control) - 1], wx.StaticText)
            assert control.GetName()
        assert not dialog.history.IsEditable()
        assert not hasattr(dialog, "zone")
        assert not dialog.profile_details.IsEditable() and not dialog.rules.IsEditable()
        assert schedule.profile.source.path in dialog.profile_details.GetValue()
        assert schedule.profile.destination.path in dialog.profile_details.GetValue()
        assert dialog.rules.GetValue() and dialog.automatic.GetLabel()
        if language == Language.GERMAN:
            assert "Intervallzeitpläne" in dialog.rules.GetValue()
            assert "Nächster Termin (lokale Windows-Zeit):" in dialog.history.GetValue()
        else:
            assert "Interval schedules" in dialog.rules.GetValue()
            assert "Next due (local Windows time):" in dialog.history.GetValue()
        expected = (
            "Übertragungen automatisch ohne &Rückfrage ausführen"
            if language == Language.GERMAN
            else "&Run transfers automatically without confirmation"
        )
        assert dialog.automatic.GetLabel() == expected
        assert dialog.automatic.GetName() == expected.replace("&", "")
        assert not dialog.automatic.GetValue()
        dialog.automatic.SetValue(True)
        dialog.trigger.SetSelection(list(Trigger).index(Trigger.DAILY))
        dialog.update()
        assert dialog.wall.IsEnabled() and not dialog.interval.IsEnabled()
        dialog.wall.SetValue("25:00")
        dialog.save()
        assert not submissions and dialog.status.text
        dialog.wall.SetValue("02:30")
        dialog.save()
        assert len(submissions) == 1
        assert submissions[0].automatic_run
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
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("trigger", list(Trigger))
@pytest.mark.parametrize("automatic", [False, True])
def test_schedule_information_follows_selection(schedule, language, trigger, automatic):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    preceding = replace(
        schedule.profile, profile_id="00000000-0000-4000-8000-000000000001"
    )
    original = replace(
        schedule,
        trigger=trigger,
        automatic_run=automatic,
        after_profile=preceding.profile_id,
    )
    submissions = []
    dialog = ScheduleDialog(
        parent,
        Translation(language),
        original,
        (schedule.profile, preceding),
        (),
        lambda *args: submissions.append(args),
    )
    markers = (
        (
            "Intervallzeitpläne",
            "Tägliche Zeitpläne",
            "Anmeldezeitpläne",
            "vorangehenden Profils",
        )
        if language == Language.GERMAN
        else (
            "Interval schedules",
            "Daily schedules",
            "Login schedules",
            "preceding profile",
        )
    )
    automatic_marker, manual_marker = (
        ("Dateien können überschrieben", "Ohne automatische Ausführung")
        if language == Language.GERMAN
        else ("files may be overwritten", "Without automatic execution")
    )

    def assert_information(selected, is_automatic):
        text = dialog.rules.GetValue()
        for candidate, marker in zip(Trigger, markers, strict=True):
            assert (marker in text) == (candidate == selected)
        assert (automatic_marker in text) == is_automatic
        assert (manual_marker in text) != is_automatic
        assert not dialog.rules.IsEditable() and dialog.rules.IsEnabled()
        assert dialog.rules.GetName()

    try:
        dialog.Show()
        app.Yield()
        assert_information(trigger, automatic)
        dialog.trigger.SetFocus()
        app.Yield()
        # Exercise the native event bindings, not just the update method.
        for selected in Trigger:
            dialog.trigger.SetSelection(list(Trigger).index(selected))
            event = wx.CommandEvent(wx.EVT_CHOICE.typeId, dialog.trigger.GetId())
            dialog.trigger.GetEventHandler().ProcessEvent(event)
            assert_information(selected, automatic)
            assert dialog.trigger.HasFocus()
        dialog.automatic.SetValue(not automatic)
        event = wx.CommandEvent(wx.EVT_CHECKBOX.typeId, dialog.automatic.GetId())
        dialog.automatic.GetEventHandler().ProcessEvent(event)
        assert_information(Trigger.SUCCESS, not automatic)
        assert not submissions and dialog.original == original
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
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
        dialog.enabled.SetValue(False)
        dialog.wall.SetValue("invalid edited time")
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
            Language.GERMAN,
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
            automatic_run=True,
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
    focused = wx.Window.FindFocus()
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
    assert wx.Window.FindFocus() == focused
    assert frame.transfers.table.GetColumnCount() == 8
    # Selection and both menu surfaces use the same real schedule handler.
    frame.transfers.table.Select(0)
    frame.transfers.table.Focus(0)
    ui.enable()
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_schedule"])
    # Source failure must not prevent revoking a saved schedule through the
    # actual dialog and worker, in either protection mode.
    state.read_on_worker(
        lambda: Path(state.config.repository.active().path).rename(
            Path(state.config.repository.active().path).with_suffix(".retained")
        )
    )
    state.owner.remotes.ready = False
    ui.enable()
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_schedule"])
    original_modal = ScheduleDialog.ShowModal
    closed = []
    save_requests = []

    def modal(dialog):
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
                "after_background": state.owner.after_background is not None,
                "editor_owned": ui.scheduling.opened,
                "loaded": ui.loaded,
                "recovery": (ui.recovery.attempted, ui.recovery.pending),
                "errors": state.errors,
                "dialogs": dialogs,
            }
        ) from exc
    assert closed == [wx.ID_OK] and not state.errors
    assert (
        state.read_on_worker(lambda: scheduler.store.schedules()[0].state)
        == ScheduleState.DISABLED
    )
    pump(
        state.app,
        lambda: (
            frame.transfers.table.GetItemText(0, 7) == frame.transfers._("Disabled")
        ),
    )
    assert wx.Window.FindFocus() == frame.transfers.table
