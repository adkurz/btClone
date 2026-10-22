"""A fresh GUI must offer recovery before configuration-dependent actions work."""

from pathlib import Path

import pytest
import wx
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_live_configuration import token
from test_native import pump
from test_phase5_remotes import ready
from test_transfers_integration import wait

from btclone.application.services import PreferencesService
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigSourceMode, ConfigState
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
def test_restart_changed_config_has_visible_recovery_and_can_create_and_preview(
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
        owner.start()
        pump(
            app,
            lambda: (
                not owner.busy
                and ui.loaded
                and owner.configuration.current.state == ConfigState.CHANGED
            ),
        )
        assert not owner.remotes.ready and not service.active()
        assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
        assert frame.transfers.resolve.IsEnabled()
        assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_resolve"])
        assert frame.transfers.runs[0].issue == Issue.TRANSFER_REVIEW
        assert frame.transfers.table.GetItemText(0, 2) == owner._(
            "New preview required"
        )
        recovery_label = (
            frame.transfers.resolve.GetLabel().replace("&", "").removesuffix("...")
        )
        assert recovery_label in frame.transfers.status.text
        assert ui.review_id == "" and service.review is None
        frame.transfers.resolve.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == frame.transfers.resolve
        if source == ConfigSourceMode.RCLONE_DEFAULT:
            event = wx.CommandEvent(wx.wxEVT_BUTTON, frame.transfers.resolve.GetId())
            frame.transfers.resolve.GetEventHandler().ProcessEvent(event)
        elif source == ConfigSourceMode.EXPLICIT_PATH:
            owner.refresh()
        else:
            event = wx.CommandEvent(wx.wxEVT_MENU, frame.actions["transfer_resolve"])
            frame.GetEventHandler().ProcessEvent(event)
        pump(app, lambda: not owner.busy and owner.remotes.ready and ui.loaded)
        assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
        assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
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
        ui.create()
        pump(app, lambda: not owner.busy and len(frame.transfers.rows) == 2)
        frame.transfers.table.Select(0)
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
        assert not dst.exists() and not errors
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
def test_unresolved_transfer_prerequisite_opens_recovery_without_switching_source(
    native_mount, monkeypatch, problem
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    from btclone.ui.transfer_controller import TransferController

    owner.transfers = ui = TransferController(owner, service)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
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
    ui.recovery.check()
    pump(
        app, lambda: not owner.busy and ui.loaded and owner.configuration.view.IsShown()
    )
    assert owner.configuration.current.state == expected
    assert not owner.remotes.ready
    assert frame.transfers.resolve.IsEnabled()
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_resolve"])
    assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
    assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
    assert state.read_on_worker(state.config.repository.active) == binding
    assert not service.active() and service.review is None and not state.errors
    if problem == "missing_file":
        state.read_on_worker(lambda: temporary.rename(path))
    else:
        monkeypatch.setenv("RCLONE_CONFIG", str(path))
    # The already open native dialog also offers a working retry, without restart.
    owner.configuration.reload()
    pump(app, lambda: not owner.busy and owner.remotes.ready)
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_create"])
    assert frame.transfers.resolve.IsEnabled()
    owner.configuration.view.Close()
    assert not state.errors
