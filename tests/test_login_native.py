"""Hidden login launches, native restoration and measured pending-write shutdown."""

import time
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest
import win32gui
import wx
from test_mount_recovery_integration import fixture
from test_native import app as app
from test_native import pump

from btclone.application.login_mounts import LoginResult
from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Language, NotificationMode
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
def test_hidden_main_frame_does_not_take_native_focus(app):
    previous = wx.Frame(None)
    target = wx.TextCtrl(previous)
    previous.Show()
    target.SetFocus()
    app.Yield()
    frame = None
    try:
        frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
        app.Yield()
        assert not win32gui.IsWindowVisible(frame.GetHandle())
        assert win32gui.GetActiveWindow() == previous.GetHandle()
        assert win32gui.GetFocus() == target.GetHandle()

        visible_on_focus = []

        def record_focus(event):
            visible_on_focus.append(win32gui.IsWindowVisible(frame.GetHandle()))
            event.Skip()

        frame.remotes.table.Bind(wx.EVT_SET_FOCUS, record_focus)
        frame.activate()
        app.Yield()
        assert visible_on_focus and all(visible_on_focus)
        assert win32gui.GetFocus() == frame.remotes.table.GetHandle()
    finally:
        if frame is not None:
            frame.Destroy()
        previous.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize(
    "mode,language",
    [
        (ConfigProtectionMode.PLAINTEXT, Language.ENGLISH),
        (ConfigProtectionMode.ENCRYPTED, Language.ENGLISH),
    ],
)
def test_hidden_login_real_mount_restore_and_pending_write_exit(
    app, configs, monkeypatch, mode, language
):
    config, mounts, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=30
    )
    mounts.save(replace(profile, automount=True))
    store = SqliteSettings(config.repository.directory)
    preferences = PreferencesService(store, WindowsDependencies(config.cancel))
    preferences.select(config.executable.path)
    preferences.settings = store.save(
        replace(
            preferences.settings,
            close_to_tray=True,
            notifications=NotificationMode.ALL,
        )
    )
    logger = activity_logger(config.repository.directory)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame,
        preferences,
        logger,
        config.cancel,
        (),
        configurations=config,
        mounts=mounts,
        login=True,
    )
    errors = []
    owner.error = errors.append
    tray = owner.desktop.tray
    balloon = Mock()
    monkeypatch.setattr(tray, "ShowBalloon", balloon)
    entered, release = Event(), Event()
    await_start = mounts._await_start

    def held_start(identity, process):
        entered.set()
        assert release.wait(12)
        return await_start(identity, process)

    monkeypatch.setattr(mounts, "_await_start", held_start)
    try:
        assert tray.installed
        owner.start()
        pump(app, lambda: entered.is_set() and bool(frame.mounts.rows), timeout=25)
        assert owner.busy and owner.mounts.starting
        assert frame.mounts.rows[0].profile_id == profile.profile_id
        frame.mounts.table.Select(0)
        frame.ProcessEvent(wx.MenuEvent(wx.EVT_MENU_OPEN.typeId, menu=frame.mount_menu))
        assert frame.GetMenuBar().IsEnabled(frame.actions["mount_force"])
        assert frame.GetMenuBar().IsEnabled(frame.actions["mount_cancel"])
        release.set()
        pump(
            app,
            lambda: (
                owner.desktop.login_mounts.attempted
                and not owner.busy
                and mounts.active()
                and balloon.called
            ),
            timeout=35,
        )
        assert not errors and not frame.IsShown()
        balloon.assert_called_once()
        assert balloon.call_args.args[1] == profile.name
        assert balloon.call_args.kwargs["flags"] == wx.ICON_INFORMATION
        handle = frame.GetHandle()
        focus = win32gui.GetFocus()
        assert win32gui.GetActiveWindow() != handle
        assert focus != handle and not win32gui.IsChild(handle, focus)
        assert not frame.installation_window.IsShown()
        initial_view = owner.configuration.current
        newer_view = replace(
            initial_view, state=ConfigState.UNAVAILABLE, remote_rows=None
        )

        def changed_during_batch():
            mounts.publish_configuration(newer_view)
            return LoginResult(initial_view)

        owner.submit(changed_during_batch, owner.desktop.login_completed, "login")
        pump(app, lambda: not owner.busy)
        assert owner.configuration.current == newer_view
        assert not owner.remotes.ready
        # Restore this test's exact initial view for the independent shutdown
        # scenario below; the ordering regression above performs no config write.
        owner.configuration.render(initial_view)
        process = mounts.processes[profile.profile_id]
        checked = []
        owner.submit(process.filesystem_ready, checked.append, "mount")
        pump(app, lambda: bool(checked) and not owner.busy)
        assert checked == [True]
        owner.desktop.restore()
        app.Yield()
        assert frame.IsShown()
        owner.mounts.next_poll = float("inf")
        profile_id = profile.profile_id
        payload = b"Native login pending shutdown - exact payload"

        def pending():
            (Path(process.target + "\\") / "shutdown.bin").write_bytes(payload)
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                if mounts.inspect(profile_id).writes.queued:
                    stats = process.call("vfs/stats")
                    cached = Path(stats["diskCache"]["path"]) / "shutdown.bin"
                    return cached, mounts.store.previous(profile_id)
                time.sleep(0.05)
            return None

        received = []
        owner.submit(pending, received.append, "mount")
        pump(app, lambda: bool(received) or bool(errors), timeout=20)
        assert not errors
        (queued,) = received
        assert queued is not None
        cached, retained = queued
        assert retained is not None
        monkeypatch.setattr(
            "btclone.ui.mount_controller.confirmation", lambda *args: True
        )
        owner.desktop.exit()
        pump(app, lambda: owner.closing, timeout=20)
        assert not mounts.active()
        assert mounts.store.previous(profile_id) == retained
        assert cached.read_bytes() == payload
        assert not (backend / "shutdown.bin").exists()
    finally:
        release.set()
        try:
            if not owner.closing:
                config.cancel.set()
                owner.closing = True
                owner._dispose()
            owner.executor.shutdown(wait=True)
            if mounts.active():
                mounts.stop(profile.profile_id, force=True)
        finally:
            app.Yield()
            owner.operation_activity.close(timeout=5)
            for handler in logger.handlers:
                handler.close()
