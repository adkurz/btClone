"""Blocked transfers recheck automatically and leave recovery dialogs to the user."""

import threading
from pathlib import Path

import pytest
import win32con
import wx
from native_keyboard_helpers import keyboard_modifiers, post_key
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from remote_servers import oauth_token as token
from test_config_native import click
from test_crypt_remotes_integration import ready
from test_native import pump
from test_transfers_integration import wait

from btclone.application.services import PreferencesService
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigState
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.transfer_form import TransferForm


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
def test_restart_loads_external_config_edit_and_can_create_and_preview(
    configs, monkeypatch, source, mode, language
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    first = TransferService(config)
    src, dst = root / "source", root / "destination"
    src.mkdir()
    p = TransferProfile.new(
        config.repository.active().config_id,
        "restart",
        Endpoint(str(src)),
        Endpoint(str(dst)),
    )
    first.save(p)
    first.preview(p.profile_id)
    previous = wait(first)
    assert previous.state == TransferState.REVIEW
    binding = config.repository.active()
    command(
        config.context(binding),
        ("config", "update", "disk", "token", token()),
        config.cancel,
    )
    changed_bytes = Path(binding.path).read_bytes()
    service = TransferService(config)
    checked = []
    original_recheck = service.recheck_configuration
    gui_thread = threading.get_ident()

    def recheck():
        assert threading.get_ident() != gui_thread
        checked.append(True)
        return original_recheck()

    monkeypatch.setattr(service, "recheck_configuration", recheck)
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(previous.run_id, confirmed=True)
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(config.cancel)
    )
    preferences.select(config.executable.path)
    logger = activity_logger(root / "state")
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame,
        preferences,
        logger,
        config.cancel,
        (),
        configurations=config,
        transfers=service,
    )
    errors = []
    owner.error = errors.append
    ui = owner.transfers
    try:
        frame.Show()
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
        app.Yield()
        frame.transfers.table.SetFocus()
        pump(app, lambda: wx.Window.FindFocus() == frame.transfers.table)
        owner.start()
        pump(
            app,
            lambda: not owner.busy and ui.loaded and owner.remotes.ready,
        )
        assert not checked and not service.active()
        current = owner.configuration.current
        assert current.state == ConfigState.READY
        assert current.binding.config_id == binding.config_id
        assert current.binding.observation != binding.observation
        assert "transfer_resolve" not in frame.actions
        assert not hasattr(frame.transfers, "resolve")
        assert frame.transfer_history.runs[0].issue == Issue.TRANSFER_REVIEW
        assert frame.transfers.table.GetItemText(0, 2) == owner._(
            "New preview required"
        )
        assert ui.review_id == "" and service.review is None
        assert wx.Window.FindFocus() == frame.transfers.table
        assert not owner.configuration.view.IsShown()
        assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
        assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"]) == (
            frame.transfers.selected() is not None
        )
        assert config.repository.active().config_id == binding.config_id
        assert Path(binding.path).read_bytes() == changed_bytes
        assert service.review is None and ui.review_id == ""

        original_modal = TransferForm.ShowModal

        def create(dialog):
            dialog.fields["name"].ChangeValue("new after recovery")
            dialog.fields["source"].ChangeValue(str(src))
            dialog.fields["destination"].ChangeValue(str(root / "second-destination"))
            wx.CallAfter(dialog.save)
            return original_modal(dialog)

        monkeypatch.setattr(TransferForm, "ShowModal", create)
        with keyboard_modifiers((win32con.VK_CONTROL, win32con.VK_LCONTROL)):
            post_key(frame.transfers.table, ord("T"))
            pump(
                app,
                lambda: (
                    len(frame.transfers.rows) == 2
                    and frame.transfers.selected() is not None
                    and frame.transfers.selected().name == "new after recovery"
                    and frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
                ),
            )
        reviews = []
        monkeypatch.setattr(
            "btclone.ui.transfer_controller.confirm_transfer",
            lambda *args: reviews.append(args[2]) or False,
        )
        ui.start()
        pump(
            app,
            lambda: (
                not owner.busy
                and ui.current is not None
                and ui.current.state == TransferState.REVIEW
            ),
        )
        assert ui.current.run_id != previous.run_id
        assert reviews and not ui.review_id
        assert not dst.exists() and not checked and not errors
    finally:
        owner.closing = True
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in logger.handlers:
            handler.close()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES[:2])
@pytest.mark.parametrize("problem", ["missing_file", "changed_default"])
def test_unresolved_transfer_prerequisite_offers_recovery_without_switching_source(
    native_mount, monkeypatch, problem
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    from btclone.ui.transfer_controller import TransferController

    owner.transfers = ui = TransferController(owner, service)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    frame.transfers.table.SetFocus()
    app.Yield()
    binding = state.read_on_worker(state.config.repository.active)
    path = Path(binding.path)
    temporary = state.root / "held-original.conf"
    if problem == "missing_file":
        state.read_on_worker(lambda: path.rename(temporary))
        expected = ConfigState.MISSING
    else:
        from btclone.infrastructure.config_files import write_private

        state.read_on_worker(lambda: write_private(temporary, path.read_bytes()))
        monkeypatch.setenv("RCLONE_CONFIG", str(temporary))
        expected = ConfigState.CHANGED
    # A real editor-default query fails on the worker before the GUI knows the
    # source is blocked. Its failure must schedule recovery automatically.
    ui.create()
    pump(app, lambda: not owner.busy and ui.loaded and ui.recovery.attempted)
    assert not owner.configuration.view.IsShown()
    assert wx.Window.FindFocus() == frame.transfers.table
    assert owner.configuration.current.state == expected
    reason = owner.configuration.view.status.text
    assert reason and reason in frame.remotes.status.text
    assert reason == frame.transfers.status.text
    assert not owner.remotes.ready
    assert "transfer_resolve" not in frame.actions
    assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
    assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
    assert state.errors == [
        Issue.CONFIG_MISSING if problem == "missing_file" else Issue.CONFIG_CONFLICT
    ]
    state.errors.clear()
    assert state.read_on_worker(state.config.repository.active) == binding
    assert not service.active() and service.review is None
    for _ in range(5):
        assert not ui.recovery.poll()
        app.Yield()
    assert not owner.configuration.view.IsShown()
    table = frame.transfers.table
    command = frame.GetMenuBar().FindItemById(frame.actions["configuration"])

    def choose_configuration(menu):
        item = next(
            item
            for item in menu.GetMenuItems()
            if item.GetItemLabel() == command.GetItemLabel()
        )
        assert item.IsEnabled() and command.IsEnabled()
        assert menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

    monkeypatch.setattr(table, "PopupMenu", choose_configuration)
    event = wx.ContextMenuEvent(
        wx.wxEVT_CONTEXT_MENU, table.GetId(), wx.DefaultPosition
    )
    event.SetEventObject(table)
    assert table.ProcessWindowEvent(event)
    app.Yield()
    assert owner.configuration.view.IsShown()
    owner.configuration.view.Close()
    app.Yield()
    assert wx.Window.FindFocus() == table
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
    app.Yield()
    action = frame.remotes.configuration_action
    action.SetFocus()
    click(action)
    app.Yield()
    assert owner.configuration.view.IsShown()
    if problem == "missing_file":
        state.read_on_worker(lambda: temporary.rename(path))
    else:
        monkeypatch.setenv("RCLONE_CONFIG", str(path))
    # The already open native dialog also offers a working retry, without restart.
    owner.configuration.reload()
    pump(app, lambda: not owner.busy and owner.remotes.ready)
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
    assert not frame.remotes.configuration_action.IsShown()
    owner.configuration.view.Close()
    app.Yield()
    assert wx.Window.FindFocus() == frame.remotes.table
    assert not state.errors
