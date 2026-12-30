"""Additive preference migration and meaningful quiet-mode behavior."""

import sqlite3
import threading
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import wx
from test_transfers import run

from btclone.application.services import PreferencesService
from btclone.domain.models import (
    Issue,
    Language,
    NotificationMode,
    OperationError,
    Settings,
    SizeUnit,
)
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountStage,
    MountState,
    WriteStatus,
)
from btclone.domain.transfer_queue import QueueResults, QueueSnapshot
from btclone.domain.transfers import TransferState
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings
from btclone.ui.mount_notifications import MountNotifications
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_history import TransferHistory


def test_v4_migration_preserves_all_preferences_and_backup(workspace):
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    path = workspace / "settings.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, language TEXT, selected TEXT, revision INTEGER, login_startup INTEGER, close_to_tray INTEGER, toggle_window_hotkey TEXT, size_unit TEXT)"
        )
        db.execute(
            "INSERT INTO settings VALUES(1,'de',NULL,42,0,1,'CTRL+ALT+F23','gb')"
        )
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=4")
    store = SqliteSettings(workspace)
    saved = store.load()
    assert saved.notifications == NotificationMode.ERRORS
    assert saved.revision == 42 and saved.language == Language.GERMAN
    assert saved.size_unit.value == "gb" and saved.close_to_tray
    backup = next(workspace.glob("settings-v4-*.sqlite3"))
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4,)
        assert db.execute("SELECT * FROM settings").fetchall() == [
            (1, "de", None, 42, 0, 1, "CTRL+ALT+F23", "gb")
        ]
    assert SqliteSettings(workspace).load() == saved


@pytest.mark.parametrize("mode", list(NotificationMode))
def test_notifications_persist_without_touching_other_settings(workspace, mode):
    service = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(threading.Event())
    )
    saved = service.desktop(Language.ENGLISH, True, notifications=mode)
    assert saved.notifications == mode and SqliteSettings(workspace).load() == saved
    assert service.language(Language.GERMAN).notifications == mode
    with pytest.raises(OperationError):
        service.store.save(replace(service.settings, notifications="quiet"))


def test_quiet_suppresses_modal_and_all_reports_once(monkeypatch):
    owner = MagicMock()
    owner.service.settings = Settings(notifications=NotificationMode.QUIET)
    owner._ = lambda text: text
    ui = SimpleNamespace(
        owner=owner,
        history_view=SimpleNamespace(older=MagicMock(), newest=MagicMock()),
        _=owner._,
    )
    history = TransferHistory(ui)
    modal = MagicMock()
    monkeypatch.setattr("btclone.ui.transfer_history.show_details", modal)
    history.notify(run(state=TransferState.FAILED))
    modal.assert_not_called()
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    completed = run(state=TransferState.SUCCEEDED, preview=False)
    history.notify(completed)
    history.notify(completed)
    owner.desktop.tray.ShowBalloon.assert_called_once()
    history.notify(run(state=TransferState.PREVIEWING))
    owner.desktop.tray.ShowBalloon.assert_called_once()


def test_rapid_completions_notify_once_per_run_and_keep_latest_status():
    owner = MagicMock()
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    ui = SimpleNamespace(owner=owner, history_view=MagicMock(), _=lambda text: text)
    history = TransferHistory(ui)
    first = run(state=TransferState.SUCCEEDED, preview=False)
    second = run(state=TransferState.SUCCEEDED, preview=False)
    second = replace(second, profile=replace(second.profile, name="second completion"))
    repeat = replace(second, run_id=str(uuid4()))
    for completed in (first, second, second, repeat, first):
        history.notify(completed)
    balloon = owner.desktop.tray.ShowBalloon
    assert [call.args[1] for call in balloon.call_args_list] == [
        first.profile.name,
        second.profile.name,
        repeat.profile.name,
    ]
    assert (
        owner.frame.SetStatusText.call_args.args[0]
        == "Transfer completed: second completion"
    )


def test_rapid_queue_batches_and_direct_completions_do_not_silence_each_other():
    ui = MagicMock()
    ui._ = lambda text: text
    ui.owner.service.settings = Settings(notifications=NotificationMode.ALL)
    history = TransferHistory(ui)
    direct = run(state=TransferState.SUCCEEDED, preview=False)
    history.notify(direct)
    for totals in (QueueResults(1), QueueResults(2), QueueResults(2, 1)):
        snapshot = QueueSnapshot(results=totals)
        history.finish_batch(snapshot)
        history.finish_batch(snapshot)
    history.notify(replace(direct, run_id=str(uuid4())))
    calls = ui.owner.desktop.tray.ShowBalloon.call_args_list
    assert len(calls) == 5
    assert calls[0].args[1] == calls[-1].args[1] == direct.profile.name
    assert [call.kwargs["flags"] for call in calls[1:4]] == [
        wx.ICON_INFORMATION,
        wx.ICON_INFORMATION,
        wx.ICON_WARNING,
    ]
    assert calls[1].args == calls[2].args


@pytest.mark.parametrize("mode", [NotificationMode.ERRORS, NotificationMode.QUIET])
def test_suppressed_success_is_not_replayed_when_notifications_are_enabled(mode):
    ui = MagicMock()
    ui._ = lambda text: text
    ui.owner.service.settings = Settings(notifications=mode)
    history = TransferHistory(ui)
    completed = run(state=TransferState.SUCCEEDED, preview=False)
    history.notify(completed)
    ui.owner.service.settings = Settings(notifications=NotificationMode.ALL)
    history.notify(run(state=TransferState.REVIEW))
    history.notify(completed)
    ui.owner.desktop.tray.ShowBalloon.assert_not_called()


@pytest.mark.parametrize("state", [TransferState.FAILED, TransferState.SUCCEEDED])
@pytest.mark.parametrize("temporary", [False, True])
def test_transfer_completion_notifies_when_dispatch_starts_another_transfer(
    monkeypatch, state, temporary
):
    finished = run(state=state, preview=False, temporary=temporary)
    next_run = run(state=TransferState.RUNNING, preview=False)
    owner, service, scheduler = MagicMock(), MagicMock(), MagicMock()
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    owner.desktop.tray.installed = True
    service.poll.return_value = finished
    service.error_output.return_value = ((), False)
    service.profiles.return_value = (finished.profile, next_run.profile)
    service.history.return_value = (next_run, finished)
    service.latest.return_value = (next_run, finished)
    scheduler.advance.return_value = finished
    scheduler.tick.return_value = next_run
    ui = TransferController.__new__(TransferController)
    vars(ui).update(
        _=lambda text: text,
        owner=owner,
        service=service,
        view=MagicMock(
            translation=SimpleNamespace(language=Language.ENGLISH),
            size_unit=SizeUnit.AUTOMATIC,
        ),
        history_view=MagicMock(),
        queue=MagicMock(storage_error=False),
        progress=SimpleNamespace(run=None, set_run=MagicMock()),
        loaded=True,
        saved_profile_id="",
        preview_dialog=None,
        failed=MagicMock(),
        enable=MagicMock(),
    )
    ui.scheduling = SchedulingController(ui, scheduler)
    ui.history = TransferHistory(ui)
    modal = MagicMock()
    monkeypatch.setattr(wx.Window, "FindFocus", lambda: None)
    monkeypatch.setattr("btclone.ui.transfer_history.show_details", modal)
    TransferController.reload(ui)
    work, render, _ = owner.submit.call_args.args
    result = work()
    scheduler.tick.assert_called_once_with(
        event=finished, dispatch=True, reset_cancel=False
    )

    render(result)
    if temporary:
        ui.progress.set_run.assert_called_once_with(finished)
    else:
        ui.progress.set_run.assert_not_called()
    render(result)

    assert ui.current == next_run
    ui.history_view.render.assert_called_with((next_run, finished))
    assert modal.call_count == int(state == TransferState.FAILED)
    assert owner.desktop.tray.ShowBalloon.call_count == int(
        state == TransferState.SUCCEEDED
    )


@pytest.fixture
def mount_notifier(monkeypatch):
    profile = MountProfile(*(str(uuid4()) for _ in range(3)), "Fixture mount")
    owner = MagicMock()
    owner._ = lambda message: message
    owner.desktop.tray.installed = True
    clock = [100.0]
    monkeypatch.setattr("btclone.ui.mount_notifications.monotonic", lambda: clock[0])
    return MountNotifications(owner), owner, profile, clock


@pytest.mark.parametrize("mode", list(NotificationMode))
def test_mount_notification_modes_and_measured_transitions(mount_notifier, mode):
    notifications, owner, profile, clock = mount_notifier
    owner.service.settings = Settings(notifications=mode)
    balloon = owner.desktop.tray.ShowBalloon
    stopped = MountObservation(profile.profile_id)
    pending = replace(stopped, state=MountState.STARTING, pid=42)
    mounted = replace(pending, state=MountState.MOUNTED, ready=True)
    degraded = replace(pending, state=MountState.DEGRADED)
    blocked = replace(mounted, state=MountState.BLOCKED, issue=Issue.MOUNT_WRITES)

    for result in (stopped, pending, replace(mounted, ready=False)):
        notifications.observe((profile,), (result,))
    balloon.assert_not_called()
    notifications.report(mounted, profile.name)
    notifications.report(degraded, profile.name)
    clock[0] += 31
    notifications.report(degraded, profile.name)
    notifications.report(mounted, profile.name)
    notifications.report(blocked, profile.name)
    notifications.report(stopped, profile.name)
    notifications.observe((profile,), (stopped,))

    flags = [call.kwargs["flags"] for call in balloon.call_args_list]
    warnings = [wx.ICON_WARNING, wx.ICON_WARNING]
    expected = {
        NotificationMode.QUIET: [],
        NotificationMode.ERRORS: warnings,
        NotificationMode.ALL: [wx.ICON_INFORMATION, *warnings, wx.ICON_INFORMATION],
    }
    assert flags == expected[mode]
    if mode == NotificationMode.ALL:
        assert balloon.call_args_list[0].args[0] != balloon.call_args_list[-1].args[0]


@pytest.mark.parametrize("batch", [True, False], ids=["login", "manual"])
def test_rapid_mounts_notify_once_per_profile(mount_notifier, batch):
    notifications, owner, first, clock = mount_notifier
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    second = replace(first, profile_id=str(uuid4()), name="Second mount")
    profiles = (first, second)
    mounted = tuple(
        MountObservation(profile.profile_id, MountState.MOUNTED, pid=pid, ready=True)
        for pid, profile in enumerate(profiles, start=42)
    )
    if batch:
        notifications.observe(profiles, mounted)
    else:
        for profile, observation in zip(profiles, mounted, strict=True):
            notifications.report(observation, profile.name)
            clock[0] += 1
    notifications.observe(profiles, mounted)
    balloon = owner.desktop.tray.ShowBalloon
    assert [call.args[1] for call in balloon.call_args_list] == [
        first.name,
        second.name,
    ]

    stopped = tuple(MountObservation(profile.profile_id) for profile in profiles)
    notifications.observe(profiles, stopped)
    assert [call.args[1] for call in balloon.call_args_list[2:]] == [
        first.name,
        second.name,
    ]
    notifications.report(replace(mounted[0], pid=44), "Renamed mount")
    assert balloon.call_count == 4


@pytest.mark.parametrize(
    "issue", [Issue.MOUNT_WRITES, Issue.MOUNT_SPACE, Issue.MOUNT_RECOVERY]
)
def test_brief_control_fault_neither_notifies_nor_silences_a_real_problem(
    mount_notifier, issue
):
    notifications, owner, profile, clock = mount_notifier
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    balloon = owner.desktop.tray.ShowBalloon
    ready = MountObservation(profile.profile_id, MountState.MOUNTED, pid=42, ready=True)
    notifications.report(ready, profile.name)
    balloon.reset_mock()
    pending = replace(
        ready,
        state=MountState.DEGRADED,
        ready=False,
        stage=MountStage.CONTROL,
        issue=Issue.RC,
        rc_grace_until=clock[0] + 10,
    )
    notifications.report(pending, profile.name)
    clock[0] += 31
    notifications.report(ready, profile.name)
    notifications.report(replace(pending, rc_grace_until=clock[0] + 10), profile.name)
    balloon.assert_not_called()
    problem = replace(pending, issue=issue, state=MountState.NEEDS_ACTION)
    notifications.report(problem, profile.name)
    balloon.assert_called_once()
    assert balloon.call_args.kwargs["flags"] == wx.ICON_WARNING


def test_mount_problems_do_not_silence_other_profiles(mount_notifier):
    notifications, owner, first, _clock = mount_notifier
    owner.service.settings = Settings(notifications=NotificationMode.ERRORS)
    second = replace(first, profile_id=str(uuid4()), name="Second mount")
    for profile in (first, second):
        problem = MountObservation(profile.profile_id, issue=Issue.MOUNT_RECOVERY)
        notifications.report(problem, profile.name)
        notifications.report(problem, profile.name)
    calls = owner.desktop.tray.ShowBalloon.call_args_list
    assert [call.args[1].splitlines()[0] for call in calls] == [first.name, second.name]


def test_mount_notifications_skip_cancellation_and_throttle_bursts(mount_notifier):
    notifications, owner, profile, clock = mount_notifier
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    balloon = owner.desktop.tray.ShowBalloon
    stopped = MountObservation(profile.profile_id)
    notifications.report(replace(stopped, issue=Issue.CANCELLED), profile.name)
    notifications.problem(Issue.CANCELLED)
    balloon.assert_not_called()

    mounted = replace(stopped, state=MountState.MOUNTED, pid=42, ready=True)
    notifications.report(mounted, profile.name)
    notifications.report(
        replace(mounted, writes=WriteStatus(failed=1, historical_errors_only=True)),
        profile.name,
    )
    assert balloon.call_count == 1
    notifications.report(replace(mounted, writes=WriteStatus(failed=1)), profile.name)
    assert balloon.call_count == 2
    forced = replace(stopped, issue=Issue.MOUNT_RECOVERY, retained=True)
    notifications.report(forced, profile.name)
    assert balloon.call_count == 2
    clock[0] += 31
    notifications.report(forced, profile.name)
    assert balloon.call_count == 2
    notifications.report(replace(mounted, pid=43), profile.name)
    assert balloon.call_args.kwargs["flags"] == wx.ICON_INFORMATION
    assert balloon.call_count == 3


def test_mount_notification_requires_tray_and_does_not_replay(mount_notifier):
    notifications, owner, profile, _clock = mount_notifier
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    owner.desktop.tray.installed = False
    problem = MountObservation(profile.profile_id, issue=Issue.MOUNT_RECOVERY)
    notifications.observe((profile,), (problem,))
    owner.desktop.tray.installed = True
    notifications.observe((profile,), (problem,))
    owner.desktop.tray.ShowBalloon.assert_not_called()


def test_mount_status_read_failure_notifies_once_until_observation_resumes(
    mount_notifier,
):
    notifications, owner, profile, clock = mount_notifier
    owner.service.settings = Settings()
    balloon = owner.desktop.tray.ShowBalloon
    notifications.inspection_failed(Issue.STATE_STORAGE)
    clock[0] += 31
    notifications.inspection_failed(Issue.STATE_STORAGE)
    balloon.assert_called_once()
    notifications.observe((profile,), (MountObservation(profile.profile_id),))
    notifications.inspection_failed(Issue.STATE_STORAGE)
    assert balloon.call_count == 2


def test_mount_notification_preserves_unicode_at_windows_buffer_boundary(
    mount_notifier,
):
    notifications, owner, profile, _clock = mount_notifier
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    profile = replace(profile, name="🚀" * 128)
    mounted = MountObservation(
        profile.profile_id, MountState.MOUNTED, pid=42, ready=True
    )
    notifications.report(mounted, profile.name)
    assert owner.desktop.tray.ShowBalloon.call_args.args[1] == "🚀" * 127
