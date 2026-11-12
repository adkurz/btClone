"""Exercise real Windows session messages without ending the test session."""

import ctypes
import threading
from ctypes import wintypes
from pathlib import Path
from unittest.mock import Mock

import pytest
import win32con
import win32gui
import wx
from test_mount_recovery_integration import fixture, idle
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


def controller(workspace, mounts, *, configuration=None):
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
    )
    return owner


def query(frame):
    handle = frame.GetHandle()
    reply = win32gui.SendMessage(handle, win32con.WM_QUERYENDSESSION, 0, 0)
    win32gui.SendMessage(handle, win32con.WM_ENDSESSION, 0, 0)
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
@pytest.mark.parametrize("scenario", ["fast", "blocked", "slow"])
def test_hidden_windows_query_and_safe_retry(app, workspace, scenario):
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

    def stop(cancel, *, writers_closed):
        attempts.append((writers_closed, threading.get_ident()))
        if scenario == "blocked" and not writers_closed:
            return Issue.MOUNT_WRITES
        if scenario == "slow" and not release.wait(10):
            return Issue.TIMEOUT
        service.active.return_value = False
        return Issue.NONE

    service.stop_for_session.side_effect = stop
    try:
        assert not owner.frame.IsShown()
        transfer = owner.transfers = Mock()
        transfer.request_exit.return_value = False
        assert not query(owner.frame)
        assert shutdown_reason(owner.frame)
        service.stop_for_session.assert_not_called()
        owner.transfers = None
        assert query(owner.frame) is (scenario == "fast")
        assert not owner.frame.IsShown()
        assert bool(shutdown_reason(owner.frame)) is (scenario != "fast")
        release.set()
        controls = []

        def retry():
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
                win32gui.SendMessage(button.GetHandle(), win32con.BM_CLICK, 0, 0)
                return
            if owner.busy or owner.desktop.shutdown.reviewing:
                wx.CallLater(10, retry)

        if scenario == "blocked":
            wx.CallAfter(retry)
        pump(app, lambda: not owner.busy and not service.active())
        assert [confirmed for confirmed, _ in attempts] == (
            [False, True] if scenario == "blocked" else [False]
        )
        assert all(thread != gui_thread for _, thread in attempts)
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
@pytest.mark.parametrize(
    "source,mode",
    [
        (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT),
        (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED),
    ],
)
def test_windows_query_uses_real_mount_writeback_checks(
    app, configs, monkeypatch, source, mode
):
    config, mounts, profile, backend = fixture(
        configs, monkeypatch, mode, source, delay=6
    )
    owner = controller(config.repository.directory, mounts, configuration=config)
    shutdown = owner.desktop.shutdown
    reviews = []
    monkeypatch.setattr(
        "btclone.ui.session_shutdown.show_details",
        lambda *args, **kwargs: reviews.append(kwargs["action"]) or False,
    )
    identity = profile.profile_id
    try:
        assert mounts.start(identity).ready
        target = mounts.processes[identity].target
        payload = b"shutdown must wait for this payload"
        (Path(target + "\\") / "pending.bin").write_bytes(payload)
        assert mounts.inspect(identity).writes.queued
        assert not query(owner.frame)
        pump(app, lambda: bool(reviews) and not shutdown.reviewing)
        assert reviews[0] and mounts.active() and mounts.store.retained(identity)
        assert idle(mounts, identity).writes.clear
        assert (backend / "pending.bin").read_bytes() == payload
        query(owner.frame)
        pump(app, lambda: not mounts.active() and not owner.busy)
        assert not mounts.store.retained(identity)
        assert query(owner.frame) and not shutdown_reason(owner.frame)
    finally:
        if mounts.active():
            mounts.stop(identity, force=True)
        dispose(app, owner)
