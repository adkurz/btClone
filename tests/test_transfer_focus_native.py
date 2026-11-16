"""Late transfer launch delivery must respect subsequent keyboard navigation."""

import threading
from pprint import pformat

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
@pytest.mark.parametrize("destination", ["profiles", "history", "activity", "global"])
def test_launch_readback_preserves_focus_after_user_navigation(
    native_mount, monkeypatch, destination
):
    state = native_mount
    owner, frame, app = state.owner, state.owner.frame, state.app
    payload = b"focus regression transfer"

    def prepare():
        (state.backend / "payload.txt").write_bytes(payload)
        service = TransferService(state.config)
        profile = TransferProfile.new(
            state.config.repository.active().config_id,
            "focus regression",
            Endpoint(str(state.backend)),
            Endpoint(str(state.root / "output")),
        )
        service.save(profile)
        return service

    service = state.read_on_worker(prepare, timeout=30)
    owner.transfers = ui = TransferController(owner, service)
    ui.next_poll = float("inf")
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    ui.view.table.Select(0)
    initial = ui.view.table
    if destination == "global":
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        initial = frame.activity_text
    initial.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() == initial, pformat(focus_state(initial))
    entered, release = threading.Event(), threading.Event()
    gui_thread = threading.get_ident()
    execute = service.execute

    def held_execute(*args, **kwargs):
        assert threading.get_ident() != gui_thread
        entered.set()
        assert release.wait(15)
        return execute(*args, **kwargs)

    monkeypatch.setattr(service, "execute", held_execute)
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer", lambda *args: True
    )
    try:
        action = frame.actions["transfer_start"]
        assert frame.GetMenuBar().IsEnabled(action)
        assert frame.ProcessWindowEvent(wx.CommandEvent(wx.EVT_MENU.typeId, action))
        pump(app, entered.is_set)
        assert wx.Window.FindFocus() == initial, pformat(focus_state(initial))
        target = initial
        if destination == "history":
            frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfer_history))
            target = frame.transfer_history.table
        elif destination == "activity":
            frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
            target = frame.activity_text
        if target != initial:
            target.SetFocus()
            app.Yield()
        assert wx.Window.FindFocus() == target, pformat(focus_state(target))
        release.set()
        pump(
            app,
            lambda: (
                not owner.busy
                and ui.current is not None
                and not ui.current.preview
                and ui.current.state == TransferState.SUCCEEDED
            ),
            timeout=30,
        )
        ui.next_poll = float("inf")
        assert wx.Window.FindFocus() == target, pformat(focus_state(target))
        assert (
            state.read_on_worker(
                lambda: (state.root / "output" / "payload.txt").read_bytes()
            )
            == payload
        )
        assert not state.errors
    finally:
        release.set()
        if service.active() or owner.busy:
            service.cancel.set()
            ui.next_poll = 0
            pump(app, lambda: not service.active() and not owner.busy, timeout=30)
        ui.next_poll = float("inf")
