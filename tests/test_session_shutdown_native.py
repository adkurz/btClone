"""Exercise real Windows session messages without ending the test session."""

import ctypes
import threading
import time
from contextlib import nullcontext
from ctypes import wintypes
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
import win32con
import win32gui
import wx
from test_config_native import click
from test_crypt_remotes_integration import ready
from test_mount_recovery_integration import fixture, idle
from test_native import app as app
from test_native import pump
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.application.transfers import TransferService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import CacheMode, VfsSettings
from btclone.domain.scheduling import OccurrenceState
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.windows_shutdown import ENDSESSION_CRITICAL
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.transfer_review import confirm_transfer, review_and_start
from btclone.ui.transfer_review_dialog import TransferReviewDialog


def controller(
    workspace,
    mounts,
    *,
    configuration=None,
    transfers=None,
    scheduler=None,
    login=False,
):
    cancel = threading.Event()
    preferences = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(cancel)
    )
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = Controller(
        frame,
        preferences,
        activity_logger(workspace),
        cancel,
        (),
        mounts=mounts,
        configurations=configuration,
        transfers=transfers,
        scheduler=scheduler,
        login=login,
    )
    return owner


def query(frame, *, cancel=True, critical=False):
    handle = frame.GetHandle()
    flags = ENDSESSION_CRITICAL if critical else 0
    reply = win32gui.SendMessage(handle, win32con.WM_QUERYENDSESSION, 0, flags)
    if cancel:
        win32gui.SendMessage(handle, win32con.WM_ENDSESSION, 0, flags)
    return bool(reply)


def shutdown_reason(frame):
    query_reason = ctypes.WinDLL("user32").ShutdownBlockReasonQuery
    query_reason.argtypes = (
        wintypes.HWND,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    )
    query_reason.restype = wintypes.BOOL
    buffer = ctypes.create_unicode_buffer(256)
    length = wintypes.DWORD(len(buffer))
    return (
        buffer.value
        if query_reason(frame.GetHandle(), buffer, ctypes.byref(length))
        else ""
    )


def dispose(app, owner):
    if owner.busy:
        pump(app, lambda: not owner.busy)
    owner.closing = True
    owner._dispose()
    app.Yield()
    for handler in owner.logger.handlers:
        handler.close()


@pytest.mark.native
@pytest.mark.parametrize("scenario", ["fast", "blocked", "slow", "slow_success"])
def test_hidden_windows_query_and_safe_retry(app, workspace, monkeypatch, scenario):
    service = Mock()
    service.active.return_value = True
    service.launch_pending.return_value = False
    service.supervisor.pending.return_value = False
    service.supervisor.inspect_all.return_value = ()
    service.profiles.return_value = ()
    service.take_configuration_view.return_value = None
    owner = controller(workspace, service)
    attempts = []
    gui_thread = threading.get_ident()
    release = threading.Event()
    worker_finished = threading.Event()

    def stop(cancel, *, writers_closed):
        attempts.append((writers_closed, threading.get_ident()))
        if scenario == "blocked" and not writers_closed:
            return Issue.MOUNT_WRITES
        if scenario == "slow":
            assert release.wait(10), "Test did not release the mount worker"
        if scenario == "slow_success":
            assert not release.wait(4.25), "The mount must outlast the old query wait"
        service.active.return_value = False
        worker_finished.set()
        return Issue.NONE

    service.stop_for_session.side_effect = stop
    try:
        assert not owner.frame.IsShown()
        transfer = owner.transfers = Mock()
        transfer.blocks_exit.return_value = True
        transfer.scheduling.pause.return_value = False
        assert not query(owner.frame)
        assert shutdown_reason(owner.frame)
        service.stop_for_session.assert_not_called()
        owner.transfers = None
        verified_checks = []
        if scenario == "slow_success":
            shutdown = owner.desktop.shutdown
            shutdown.reason.clear()
            verified_stop = shutdown._verified_stop

            def verify_with_reason(wait):
                verified_checks.append((wait, bool(shutdown_reason(owner.frame))))
                return verified_stop(wait)

            monkeypatch.setattr(shutdown, "_verified_stop", verify_with_reason)
        accepted = scenario in {"fast", "slow_success"}
        assert (
            query(
                owner.frame, cancel=scenario != "blocked", critical=scenario == "slow"
            )
            is accepted
        )
        assert not owner.frame.IsShown()
        assert bool(shutdown_reason(owner.frame)) is not accepted
        if scenario == "slow_success":
            assert verified_checks == [(30.0, True)]
        release.set()
        controls = []
        review_deadline = time.monotonic() + 7
        review_timer = None

        def retry():
            nonlocal review_timer
            for window in wx.GetTopLevelWindows():
                if not isinstance(window, wx.Dialog) or not window.IsModal():
                    continue
                try:
                    text = next(
                        child
                        for child in window.GetChildren()
                        if isinstance(child, wx.TextCtrl)
                    )
                    button = next(
                        child
                        for child in window.GetChildren()
                        if isinstance(child, wx.Button)
                        and child.GetLabel() == "Retry safe unmount"
                    )
                    controls.append(
                        (text.IsEditable(), text.GetValue(), button.IsEnabled())
                    )
                except StopIteration:
                    window.EndModal(wx.ID_CANCEL)
                    return
                wx.CallLater(
                    1000,
                    lambda window=window: (
                        window.EndModal(wx.ID_CANCEL)
                        if window and window.IsModal()
                        else None
                    ),
                )
                click(button)
                return
            if time.monotonic() < review_deadline:
                review_timer = wx.CallLater(10, retry)

        if scenario == "blocked":
            shutdown = owner.desktop.shutdown
            pump(app, lambda: shutdown.result is None)
            assert shutdown.awaiting_end and not shutdown.reviewing
            assert not owner.frame.IsShown()
            win32gui.SendMessage(owner.frame.GetHandle(), win32con.WM_ENDSESSION, 0, 0)
            wx.CallAfter(retry)
        try:
            if scenario == "slow":
                # The query reply is independent of GUI delivery. Drive the
                # same result drain as the controller timer while testing it.
                assert worker_finished.wait(5), (
                    owner.busy,
                    owner.desktop.shutdown.waiting,
                    attempts,
                )
                deadline = time.monotonic() + 20
                while owner.busy or service.active():
                    assert time.monotonic() < deadline, (
                        owner.busy,
                        service.active(),
                        owner.results.qsize(),
                        attempts,
                    )
                    owner._drain(None)
                    time.sleep(0.01)
            else:
                pump(
                    app,
                    lambda: (
                        worker_finished.is_set()
                        and owner.desktop.shutdown.result is None
                    ),
                    timeout=20,
                )
        finally:
            if review_timer is not None:
                review_timer.Stop()
        assert [confirmed for confirmed, _ in attempts] == (
            [False, True] if scenario == "blocked" else [False]
        )
        assert all(thread != gui_thread for _, thread in attempts)
        assert not service.active()
        if scenario == "blocked":
            assert len(controls) == 1
            editable, details, enabled = controls[0]
            assert not editable and details and enabled
        assert query(owner.frame)
        assert not shutdown_reason(owner.frame) and not owner.closing
    finally:
        release.set()
        dispose(app, owner)


@pytest.mark.native
def test_login_profile_read_failure_releases_shutdown_before_reporting(
    app, workspace, monkeypatch
):
    service = Mock()
    view = service.configurations.reload.return_value
    view.state = ConfigState.READY
    service.launch_scope.side_effect = nullcontext
    service.active.return_value = False
    service.launch_pending.return_value = False
    service.supervisor.pending.return_value = False
    service.supervisor.inspect_all.return_value = ()
    service.take_configuration_view.return_value = None
    service.stop_for_session.return_value = Issue.NONE
    service.profiles.side_effect = [OperationError(Issue.STATE_STORAGE), ()]
    owner = controller(workspace, service, login=True)
    owner.mounts.loaded = True
    owner.mounts.next_poll = float("inf")
    error = owner.error
    reports = []

    def report(issue):
        # A Windows query can arrive while a foreground error is being delivered.
        reports.append(
            (
                issue,
                owner.mounts.starting,
                query(owner.frame),
                shutdown_reason(owner.frame),
            )
        )
        error(issue)

    monkeypatch.setattr(owner, "error", report)
    try:
        owner.desktop.configuration_loaded(view)
        owner.desktop.poll()
        assert owner.mounts.starting
        pump(app, lambda: bool(reports) and not owner.busy)
        assert reports == [(Issue.STATE_STORAGE, False, True, "")]
        pump(app, lambda: owner.mounts.loaded and service.profiles.call_count == 2)
        assert query(owner.frame)
        service.stop_for_session.assert_not_called()
        service.start.assert_not_called()
    finally:
        dispose(app, owner)


@pytest.mark.native
@pytest.mark.integration
def test_schedule_waits_for_cancelled_session_end(app, configs, monkeypatch):
    scheduler, service, schedule, _, destination, config = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    now = datetime.now(UTC)
    scheduler.save(schedule, now - timedelta(hours=20))
    pending = scheduler.store.schedules()
    owner = controller(
        config.repository.directory,
        MountService(config),
        configuration=config,
        transfers=service,
        scheduler=scheduler,
    )
    dialog = wx.Dialog(owner.frame)
    hwnd = dialog.GetHandle()
    try:
        # Any top-level window can receive the query, including an owned dialog.
        assert win32gui.SendMessage(hwnd, win32con.WM_QUERYENDSESSION, 0, 0x80000000)
        pump(app, lambda: owner.transfers.loaded and not owner.busy)
        assert scheduler.current is None and not service.active()
        assert (
            scheduler.store.history() == () and scheduler.store.schedules() == pending
        )
        assert not tuple(destination.iterdir())
        assert owner.transfers.scheduling.paused

        win32gui.SendMessage(hwnd, win32con.WM_ENDSESSION, 0, 0x80000000)
        pump(
            app,
            lambda: (
                (destination / "new.txt").is_file()
                and not owner.busy
                and not service.active()
                and scheduler.current is None
            ),
            timeout=20,
        )
        assert not owner.transfers.scheduling.paused
        (finished,) = service.history()
        assert finished.state == TransferState.SUCCEEDED and not finished.preview
        assert scheduler.store.history()[0].run_id == finished.run_id
        assert (destination / "new.txt").read_bytes() == b"scheduled exact payload"
    finally:
        win32gui.SendMessage(hwnd, win32con.WM_ENDSESSION, 0, 0x80000000)
        if service.active():
            service.cancel.set()
            pump(app, lambda: not service.active() and not owner.busy)
        dialog.Destroy()
        dispose(app, owner)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize(
    "source,protection,temporary",
    [
        (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.PLAINTEXT, False),
        (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.ENCRYPTED, True),
    ],
    ids=["profile-current-preview", "temporary-older-preview"],
)
def test_open_review_waits_for_cancelled_session_end(
    app, configs, monkeypatch, source, protection, temporary
):
    _, service, schedule, _, destination, config = configured(
        configs, monkeypatch, source, protection
    )
    profile = schedule.profile
    if temporary:
        profile = replace(profile, profile_id=str(uuid4()))
    service.preview(profile if temporary else profile.profile_id, temporary=temporary)
    preview = wait(service)
    assert preview.state == TransferState.REVIEW
    if temporary:
        run, prepared, _ = service.review
        service.review = run, prepared, time.monotonic() - 600
    owner = controller(
        config.repository.directory,
        MountService(config),
        configuration=config,
        transfers=service,
    )
    ui = owner.transfers
    ui.current = preview
    owner.frame.Show()
    original_modal = TransferReviewDialog.ShowModal
    errors, prompts = [], []

    def choose(message):
        if message.GetMessageDialogStyle() & wx.CANCEL:
            if not prompts:
                assert not query(message.GetParent(), cancel=False)
            prompts.append("old-preview")
        else:
            prompts.append("shutdown")
        return wx.ID_NO

    def show(dialog):
        deadline = time.monotonic() + 15
        checked_pause = False

        def step():
            nonlocal checked_pause
            try:
                assert time.monotonic() < deadline
                if owner.busy or not dialog.valid():
                    wx.CallLater(25, step)
                    return
                if not checked_pause:
                    if not temporary:
                        assert not query(dialog, cancel=False)
                    # The stale-preview case receives the query inside the
                    # old-preview confirmation, before its affirmative action.
                    dialog.accept()
                    assert dialog.IsModal() and ui.scheduling.launch_paused
                    dialog.update()
                    assert (
                        not dialog.start.IsEnabled() and not dialog.refresh.IsEnabled()
                    )
                    assert not dialog.enqueue.IsEnabled()
                    dialog.accept(queue=True)
                    assert dialog.warning.IsShown() and dialog.cancel.IsEnabled()
                    dialog.renew()
                    assert dialog.IsModal() and not service.active()
                    assert not (destination / "new.txt").exists()
                    checked_pause = True
                    win32gui.SendMessage(
                        dialog.GetHandle(), win32con.WM_ENDSESSION, 0, 0
                    )
                    wx.CallLater(25, step)
                    return
                if ui.scheduling.launch_paused:
                    wx.CallLater(25, step)
                    return
                assert not shutdown_reason(owner.frame)
                assert service.review[0].run_id == preview.run_id
                dialog.update()
                assert dialog.start.IsEnabled() and dialog.refresh.IsEnabled()
                assert dialog.enqueue.IsEnabled()
                dialog.accept()
            except BaseException as exc:
                errors.append(exc)
                if dialog.IsModal():
                    dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(step)
        return original_modal(dialog)

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", choose)
    monkeypatch.setattr(TransferReviewDialog, "ShowModal", show)
    try:
        review_and_start(ui, preview, confirm_transfer)
        assert not errors
        assert prompts == (
            ["old-preview", "shutdown", "old-preview"] if temporary else ["shutdown"]
        )
        pump(
            app,
            lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED,
            timeout=20,
        )
        assert (destination / "new.txt").read_bytes() == b"scheduled exact payload"
        assert sum(not run.preview for run in service.history()) == 1
    finally:
        win32gui.SendMessage(owner.frame.GetHandle(), win32con.WM_ENDSESSION, 0, 0)
        if service.active():
            service.cancel.set()
            pump(app, lambda: not service.active() and not owner.busy)
        dispose(app, owner)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("accept", [True, False], ids=["yes", "no"])
def test_exit_while_admitted_schedule_validates(app, configs, monkeypatch, accept):
    scheduler, service, schedule, _, destination, config = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    scheduler.save(
        schedule,
        datetime.now(UTC) - timedelta(hours=20),
    )
    owner = controller(
        config.repository.directory,
        MountService(config),
        configuration=config,
        transfers=service,
        scheduler=scheduler,
    )
    entered, release = threading.Event(), threading.Event()
    validate = scheduler.validate
    start = TransferProcess.start
    process_starts, errors = [], []

    def delayed_validation(schedule):
        entered.set()
        assert release.wait(20), "Exit did not release schedule validation"
        return validate(schedule)

    def observe_start(process, *args, **kwargs):
        process_starts.append(process.run)
        return start(process, *args, **kwargs)

    def choose(dialog):
        assert owner.transfers.scheduling.dispatching()
        assert owner.busy and not service.active() and not service.cancel.is_set()
        return wx.ID_YES if accept else wx.ID_NO

    monkeypatch.setattr(scheduler, "validate", delayed_validation)
    monkeypatch.setattr(TransferProcess, "start", observe_start)
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", choose)
    monkeypatch.setattr(owner, "error", errors.append)
    try:
        pump(app, entered.is_set, timeout=20)
        owner.desktop.exit()
        assert service.cancel.is_set() is accept
        assert owner.transfers.exit.waiting is accept
        release.set()

        pump(
            app,
            lambda: (
                scheduler.current is None
                and not owner.busy
                and not service.active()
                and owner.closing is accept
            ),
            timeout=25,
        )
        (occurrence,) = scheduler.store.history()
        assert not errors
        if accept:
            assert not process_starts and not service.history()
            assert occurrence.issue == Issue.CANCELLED
            assert not tuple(destination.iterdir())
        else:
            (run,) = service.history()
            assert len(process_starts) == 1 and run.run_id == occurrence.run_id
            assert occurrence.state == OccurrenceState.SUCCEEDED and not run.preview
            assert (destination / "new.txt").read_bytes() == b"scheduled exact payload"
    finally:
        release.set()
        if not owner.closing:
            if service.active():
                service.cancel.set()
            dispose(app, owner)
        else:
            app.Yield()
            for handler in owner.logger.handlers:
                handler.close()


@pytest.mark.native
@pytest.mark.integration
def test_discard_queue_and_exit_during_foreground_work(app, configs, monkeypatch):
    config, _, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    service = TransferService(config)
    binding = config.verified_active()
    draft = TransferProfile.new(
        binding.config_id,
        "Draft",
        Endpoint(str(root / "src")),
        Endpoint(str(root / "dst")),
    )
    service.queue.add(draft, binding, draft=True)
    owner = controller(
        config.repository.directory,
        MountService(config),
        configuration=config,
        transfers=service,
    )
    release = threading.Event()
    choose = Mock(return_value=wx.ID_NO)
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", choose)
    try:
        view = owner.frame.transfer_queue
        pump(app, lambda: bool(view.snapshot.manual) and not owner.busy)
        owner.submit(lambda: release.wait(10), lambda _: None, "configuration")
        owner.desktop.exit()
        assert owner.busy and not owner.closing
        assert owner.transfers.exit.waiting and owner.transfers.scheduling.launch_paused
        release.set()
        pump(app, lambda: owner.closing)
        choose.assert_called_once()
        assert not service.queue.store.load().manual
    finally:
        release.set()
        if not owner.closing:
            dispose(app, owner)
        else:
            app.Yield()
            for handler in owner.logger.handlers:
                handler.close()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("windows_shutdown", [False, True], ids=["exit", "shutdown"])
@pytest.mark.parametrize("accept", [False, True], ids=["no", "yes"])
@pytest.mark.parametrize(
    "source,protection",
    [
        (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT),
        (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED),
    ],
    ids=["default-plaintext", "explicit-encrypted"],
)
def test_running_sync_exit_confirmation(
    app, configs, monkeypatch, windows_shutdown, accept, source, protection
):
    config, _, root = ready(configs, protection, source, monkeypatch)
    service = TransferService(config)
    source_directory = root / "source"
    destination = root / "destination"
    source_directory.mkdir()
    payload = source_directory / "payload.bin"
    payload.write_bytes(b"a" * (2 * 1024 * 1024))
    profile = replace(
        TransferProfile.new(
            config.verified_active().config_id,
            "Shutdown sync",
            Endpoint(str(source_directory)),
            Endpoint(str(destination)),
        ),
        kind=TransferKind.SYNC,
        bandwidth=256 * 1024,
    )
    service.save(profile)
    service.preview(profile.profile_id)
    preview = wait(service)
    owner = controller(
        config.repository.directory,
        MountService(config),
        configuration=config,
        transfers=service,
    )
    prompts = []

    def choose(dialog):
        assert dialog.GetMessageDialogStyle() & wx.YES_NO == wx.YES_NO
        assert dialog.GetMessageDialogStyle() & wx.NO_DEFAULT
        assert service.active() and not service.cancel.is_set() and not owner.closing
        assert owner.transfers.scheduling.launch_paused
        if windows_shutdown:
            assert dialog.HasFlag(wx.DIALOG_NO_PARENT)
            assert not owner.frame.IsShown()
            assert not query(owner.frame)
        else:
            assert owner.frame.IsShown()
        prompts.append(dialog.GetTitle())
        return wx.ID_YES if accept else wx.ID_NO

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", choose)
    try:
        assert service.execute(preview.run_id, confirmed=True).state.active
        process = service.process.process
        assert process.poll() is None
        if windows_shutdown:
            assert not query(owner.frame, cancel=False)
            assert shutdown_reason(owner.frame)
            app.Yield()
            assert not prompts and not service.cancel.is_set()
            win32gui.SendMessage(owner.frame.GetHandle(), win32con.WM_ENDSESSION, 0, 0)
            pump(app, lambda: bool(prompts))
        else:
            owner.desktop.exit()
        assert len(prompts) == 1 and not owner.closing
        assert service.cancel.is_set() is accept

        pump(
            app,
            lambda: (
                owner.closing
                if accept and not windows_shutdown
                else not service.active()
                and (not windows_shutdown or not shutdown_reason(owner.frame))
            ),
            timeout=30,
        )
        assert len(prompts) == 1 and process.poll() is not None
        assert not service.active() and owner.closing is (
            accept and not windows_shutdown
        )
        terminal = TransferState.CANCELLED if accept else TransferState.SUCCEEDED
        assert any(
            run.state == terminal and not run.preview for run in service.history()
        )
        if not accept:
            assert (destination / payload.name).read_bytes() == payload.read_bytes()
        if windows_shutdown:
            assert query(owner.frame)
    finally:
        if not owner.closing:
            if service.active():
                service.cancel.set()
                pump(app, lambda: not service.active())
            dispose(app, owner)
        else:
            app.Yield()
            for handler in owner.logger.handlers:
                handler.close()


@pytest.mark.native
@pytest.mark.parametrize(
    "source,protection,cache_mode",
    [
        (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT, None),
        (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED, CacheMode.OFF),
    ],
)
def test_windows_query_unmounts_idle_writable_drive_without_cache(
    app, configs, monkeypatch, source, protection, cache_mode
):
    config, mounts, profile, _ = fixture(configs, monkeypatch, protection, source)
    profile = replace(profile, vfs=VfsSettings(cache_mode=cache_mode))
    mounts.save(profile)
    owner = controller(config.repository.directory, mounts, configuration=config)
    review = Mock(return_value=False)
    monkeypatch.setattr("btclone.ui.session_shutdown.show_details", review)
    try:
        assert mounts.start(profile.profile_id).ready
        assert query(owner.frame)
        # A deferred configuration reload can occupy the worker after stop delivery.
        pump(app, lambda: owner.desktop.shutdown.result is None)
        assert not mounts.active()
        assert mounts.store.retained(profile.profile_id) is None
        assert not shutdown_reason(owner.frame)
        review.assert_not_called()
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)
        dispose(app, owner)


@pytest.mark.native
@pytest.mark.parametrize(
    "scenario", ["idle", "cached-read", "metadata-only", "queued", "late-write"]
)
@pytest.mark.parametrize(
    "source,mode",
    [
        (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT),
        (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED),
    ],
)
def test_windows_query_retains_only_pending_writes(
    app, configs, monkeypatch, source, mode, scenario
):
    pending = scenario in {"queued", "late-write"}
    config, mounts, profile, backend = fixture(
        configs, monkeypatch, mode, source, delay=600
    )
    owner = controller(config.repository.directory, mounts, configuration=config)
    reviews = []
    readbacks = []
    monkeypatch.setattr(
        "btclone.ui.session_shutdown.show_details",
        lambda *args, **kwargs: reviews.append(kwargs["action"]) or False,
    )
    identity = profile.profile_id
    try:
        assert mounts.start(identity).ready
        target = mounts.processes[identity].target
        payload = b"queued writes survive Windows session stop"
        target_root = Path(target + "\\")

        def queue_write():
            (target_root / "pending.bin").write_bytes(payload)
            deadline = time.monotonic() + 5
            process = mounts.processes[identity]
            while process.call("vfs/stats")["diskCache"]["uploadsQueued"] != 1:
                assert time.monotonic() < deadline
                time.sleep(0.05)

        if scenario == "queued":
            queue_write()
        else:
            if scenario == "cached-read":
                (backend / "cached.txt").write_bytes(payload)
                assert (target_root / "cached.txt").read_bytes() == payload
                stats = mounts.processes[identity].call("vfs/stats")
                cached = Path(stats["diskCache"]["path"]) / "cached.txt"
                assert cached.is_file()
            assert idle(mounts, identity).writes.clear
            if scenario == "metadata-only":
                stats = mounts.processes[identity].call("vfs/stats")["diskCache"]
                cached = Path(stats["path"]) / "metadata-only.txt"
                metadata = Path(stats["pathMeta"]) / cached.name
                metadata.write_bytes(b'{"Dirty":false,"Rs":null,"Size":42}')
        if scenario == "late-write":
            status = mounts._unmount_status

            def write_after_last_sample(process):
                result = status(process)
                assert result[0].queued == 0 and result[1] is False
                queue_write()
                return result

            monkeypatch.setattr(mounts, "_unmount_status", write_after_last_sample)
        reload = config.reload

        def readback():
            readbacks.append(owner.desktop.shutdown.awaiting_end)
            return reload()

        monkeypatch.setattr(config, "reload", readback)
        # The ordinary query has time for rclone's cooperative exit. The
        # critical flag exercises the shorter deadline without signing out.
        critical = scenario == "queued"
        assert query(owner.frame, cancel=False, critical=critical) is not critical
        pump(app, lambda: not mounts.active() and not owner.busy)
        assert not readbacks and not reviews
        assert (mounts.store.retained(identity) is not None) is pending
        if scenario == "late-write":
            monkeypatch.setattr(mounts, "_unmount_status", status)
        if scenario == "cached-read":
            assert cached.is_file()
        if scenario == "metadata-only":
            assert not cached.exists()
            assert metadata.read_bytes() == b'{"Dirty":false,"Rs":null,"Size":42}'
        win32gui.SendMessage(owner.frame.GetHandle(), win32con.WM_ENDSESSION, 0, 0)
        assert query(owner.frame) and not shutdown_reason(owner.frame)
        pump(app, lambda: bool(readbacks) and not owner.busy and owner.mounts.loaded)
        assert readbacks == [False]
        assert owner.remotes.ready
        assert not (backend / "pending.bin").exists()
        table = owner.mounts.view.table
        status_column = 4
        assert table.GetItemText(0, status_column) == (
            "Unmounted (resume)" if pending else "Stopped"
        )
        if not pending:
            return
        assert mounts.start(identity, recover=True).ready
        process = mounts.processes[identity]
        (entry,) = process.call("vfs/queue")["queue"]
        assert entry["name"] == "pending.bin" and process.client is not None
        # Release the test-owned upload only after verifying it survived remount.
        process.client.post(
            process.url + "/vfs/queue-set-expiry",
            json={"id": entry["id"], "expiry": -1},
        ).raise_for_status()
        assert idle(mounts, identity).writes.clear
        owner.mounts.reload()
        pump(app, lambda: not owner.busy)
        assert table.GetItemText(0, status_column) == "Mounted"
        assert (backend / "pending.bin").read_bytes() == payload
        assert not mounts.stop(identity, writers_closed=True).retained
    finally:
        if mounts.active():
            mounts.stop(identity, force=True)
        dispose(app, owner)
