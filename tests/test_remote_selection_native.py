"""Temporary unavailability hides stale rows without losing same-source selection."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import win32con
import wx
from native_context_helpers import context_command
from native_keyboard_helpers import keyboard_modifiers, post_key
from test_crypt_remotes_integration import ready
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    Observation,
)
from btclone.domain.models import Language
from btclone.domain.remotes import Remote
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.remote_controller import RemoteController

pytestmark = pytest.mark.native


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("transition", ["recover", "switch", "removed", "unknown"])
def test_remote_selection_recovery_restores_only_a_matching_identity(
    workspace, language, transition
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=False,
        closing=False,
        configuration=SimpleNamespace(rclone_ready=lambda: True),
        mounts=SimpleNamespace(render_current=MagicMock()),
    )
    controller = RemoteController(owner, SimpleNamespace())
    path = str(workspace / "config.conf")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(workspace),
        Observation(
            path, path, "0" * 64, "original", ConfigProtectionMode.PLAINTEXT, True, True
        ),
    )
    remote = Remote(binding.config_id, str(uuid4()), "0" * 64, "fixture", "local")
    first = replace(remote, remote_id=str(uuid4()), name="first")
    controller.configuration_changed(
        ConfigView(binding, ConfigState.READY, remote_rows=(remote, first))
    )
    frame.remotes.table.Select(1)
    frame.remotes.table.Focus(1)
    frame.Show()
    app.Yield()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    app.Yield()
    frame.mounts.table.SetFocus()
    app.Yield()
    try:
        assert wx.Window.FindFocus() == frame.mounts.table
        controller.configuration_changed(ConfigView(binding, ConfigState.CHANGED))
        app.Yield()
        assert not frame.remotes.rows and not controller.ready
        assert [key for key in controller.handlers if controller.allowed(key)] == [
            "remote_refresh"
        ]
        assert wx.Window.FindFocus() == frame.mounts.table
        if transition == "unknown":
            controller.configuration_changed(ConfigView(None, ConfigState.UNAVAILABLE))
        if transition == "switch":
            binding = replace(binding, config_id=str(uuid4()))
            remote = replace(remote, config_id=binding.config_id)
            first = replace(first, config_id=binding.config_id)
        elif transition == "removed":
            remote = replace(remote, remote_id=str(uuid4()))
        refreshed = replace(remote, revision="1" * 64)
        first = replace(first, revision=refreshed.revision)
        controller.configuration_changed(
            ConfigView(binding, ConfigState.READY, remote_rows=(refreshed, first))
        )
        app.Yield()
        assert frame.remotes.selected() == (
            refreshed if transition == "recover" else None
        )
        assert frame.remotes.table.GetFocusedItem() == (
            1 if transition == "recover" else 0
        )
        assert controller.unavailable_selection is None
        assert wx.Window.FindFocus() == frame.mounts.table
    finally:
        frame.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_reload_recovers_missing_configuration_from_remote_list(
    app, configs, monkeypatch, source, mode
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        remotes.begin("fixture", "local", {})
    path = Path(service.verified_active().path)
    parked = path.with_suffix(".parked")
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    preferences.select(service.executable.path)
    logger = activity_logger(root / "state")
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    configuration = owner.configuration
    remotes_ui = owner.remotes
    assert configuration is not None and remotes_ui is not None
    panel = frame.remotes
    table = panel.table
    errors = []
    monkeypatch.setattr(owner, "error", errors.append)
    caption = remotes_ui.captions["remote_refresh"]

    def loaded(state):
        pump(app, lambda: not owner.busy and configuration.current.state == state)
        assert not errors
        assert not configuration.view.IsShown()
        assert wx.Window.FindFocus() == table

    def shortcut(key, modifiers=()):
        with keyboard_modifiers(modifiers):
            post_key(table, key)
            loaded(ConfigState.READY)

    def keyboard_context(key):
        def choose(menu):
            enabled = [item for item in menu.GetMenuItems() if item.IsEnabled()]
            assert [item.GetItemLabel() for item in enabled] == [caption]
            menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, enabled[0].GetId()))

        event = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
        event.SetKeyCode(key)
        event.SetShiftDown(key == wx.WXK_F10)
        with monkeypatch.context() as patch:
            patch.setattr(table, "PopupMenu", choose)
            assert table.ProcessWindowEvent(event)

    frame.Show()
    frame.Raise()
    app.Yield()
    table.SetFocus()
    try:
        configuration.reload()
        loaded(ConfigState.READY)
        selected = panel.selected()
        assert selected is not None
        for reload_remotes in (
            lambda: context_command(monkeypatch, table, caption),
            lambda: shortcut(win32con.VK_F5),
            lambda: shortcut(ord("R"), (win32con.VK_CONTROL, win32con.VK_LCONTROL)),
            lambda: keyboard_context(wx.WXK_F10),
            lambda: keyboard_context(wx.WXK_WINDOWS_MENU),
        ):
            path.rename(parked)
            context_command(monkeypatch, table, caption)
            loaded(ConfigState.MISSING)
            assert panel.selected() is None and not panel.rows
            parked.rename(path)
            reload_remotes()
            loaded(ConfigState.READY)
            assert panel.selected() == selected
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
