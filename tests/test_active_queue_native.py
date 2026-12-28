"""Queue controls must not interrupt a running rclone transfer."""

from dataclasses import replace

import pytest
import win32con
import wx
from native_context_helpers import context_command
from native_keyboard_helpers import after_native_messages, keyboard_modifiers, post_key
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from native_setup_helpers import click
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.transfer_queue import QueueState
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_queue_edits_and_cancellation_during_active_copy(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app = state.owner, state.app
    frame = owner.frame
    target = state.root / "slow-destination"
    second = state.root / "removed-draft"

    def setup():
        service = TransferService(state.config)
        binding = state.config.verified_active()
        (state.backend / "data.bin").write_bytes(b"q" * (4 * 1024 * 1024))
        profile = TransferProfile.new(
            binding.config_id,
            "slow profile",
            Endpoint(str(state.backend)),
            Endpoint(str(target)),
        )
        profile = replace(profile, bandwidth=32768)
        service.save(profile)
        service.queue.add(profile, binding)
        return service

    service = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service)
    view = frame.transfer_queue
    frame.notebook.SetSelection(frame.notebook.FindPage(view))
    ui.reload()
    try:
        pump(
            app,
            lambda: (
                not owner.busy
                and view.snapshot.running
                and ui.current
                and ui.current.metrics.bytes
            ),
            timeout=30,
        )
        running = view.snapshot.running
        assert ui.current.run_id == running.entry_id
        assert view.table.GetItemText(0, 4)
        click(view.pause)
        pump(app, lambda: not ui.queue.pending and view.snapshot.paused)
        assert service.active() and view.snapshot.running == running

        frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
        app.Yield()
        ui.view.table.Select(0)
        ui.view.table.Focus(0)
        ui.view.table.SetFocus()
        app.Yield()
        processed, exits = [], []
        monkeypatch.setattr(owner.desktop, "exit", lambda: exits.append(True))
        monkeypatch.setattr(ui.queue, "confirm", lambda: True)
        with keyboard_modifiers(
            (
                win32con.VK_CONTROL,
                win32con.VK_LCONTROL,
                win32con.VK_SHIFT,
                win32con.VK_LSHIFT,
            )
        ):
            post_key(ui.view.table, ord("Q"))
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        assert not exits
        assert ui.queue.pending or len(view.snapshot.entries) == 2, (
            ui.availability(),
            state.errors,
        )
        pump(app, lambda: not ui.queue.pending and len(view.snapshot.entries) == 2)
        original = TransferForm.ShowModal
        observed = []

        def edit(dialog):
            def save():
                observed.append((dialog.defer.GetValue(), dialog.defer.IsEnabled()))
                dialog.fields["source"].ChangeValue(str(state.backend))
                dialog.fields["destination"].ChangeValue(str(second))
                dialog.save()

            wx.CallAfter(save)
            return original(dialog)

        monkeypatch.setattr(TransferForm, "ShowModal", edit)
        ui.create_temporary()
        pump(
            app,
            lambda: not ui.queue.pending and len(view.snapshot.entries) == 3,
            timeout=20,
        )
        assert observed == [(True, False)]
        assert view.snapshot.entries[-1].state == QueueState.REVIEW
        frame.notebook.SetSelection(frame.notebook.FindPage(view))
        app.Yield()
        view.table.Select(2)
        view.table.Focus(2)
        view.table.SetFocus()
        app.Yield()
        draft = view.selected()
        assert draft == view.snapshot.entries[2]
        processed.clear()
        with keyboard_modifiers((win32con.VK_MENU, win32con.VK_LMENU)):
            post_key(view.table, win32con.VK_HOME)
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        assert ui.queue.pending or view.snapshot.entries[1] == draft, (
            view.selected(),
            state.errors,
            ui.queue.available(),
        )
        pump(app, lambda: not ui.queue.pending and view.snapshot.entries[1] == draft)
        assert view.selected() == draft and view.snapshot.running == running
        monkeypatch.setattr(
            "btclone.ui.transfer_queue.confirmation", lambda *args: True
        )
        click(view.clear)
        pump(app, lambda: not ui.queue.pending and view.snapshot.entries == (running,))
        assert service.active() and ui.current.run_id == running.entry_id
        view.table.Select(0)
        view.table.Focus(0)
        context_command(monkeypatch, view.table, ui.queue.captions["cancel"])
        pump(app, lambda: not owner.busy and not view.snapshot.entries, timeout=25)
        assert not service.active() and ui.current.state == TransferState.CANCELLED
        assert not second.exists() and not state.errors
        assert len(state.read_on_worker(service.history)) == 1
    finally:
        if service.active():
            service.cancel.set()
            ui.next_poll = 0
            pump(app, lambda: not service.active() and not owner.busy, timeout=20)
