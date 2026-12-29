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
from btclone.domain.models import TransferLimits
from btclone.domain.transfer_queue import QueueState
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review_dialog import TransferReviewDialog


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_direct_profile_menu_and_live_queue_rows(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app = state.owner, state.app
    frame = owner.frame

    def setup():
        service = TransferService(state.config)
        binding = state.config.verified_active()
        service.queue.configure(TransferLimits(2, 262144))
        (state.backend / "data.bin").write_bytes(b"q" * 8000000)
        for name, folder in (("Alpha", "one"), ("Beta", "two"), ("Gamma", "one/sub")):
            service.save(
                TransferProfile.new(
                    binding.config_id,
                    name,
                    Endpoint(str(state.backend)),
                    Endpoint(str(state.root / folder)),
                )
            )
        return service

    service = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service)
    view, table = frame.transfer_queue, ui.view.table
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    first, second, conflict = ui.view.rows

    def menu(profile, command=None):
        ui.view.select_profile(profile.profile_id)
        captured = []

        def capture(popup):
            items = {
                i.GetItemLabel(): i for i in popup.GetMenuItems() if not i.IsSeparator()
            }
            actions = ("run_now", "enqueue", "start")
            assert list(items)[:3] == [ui.captions[k] for k in actions]
            preview = items[ui.captions["start"]].GetAccel()
            assert preview.GetFlags() == wx.ACCEL_CTRL | wx.ACCEL_SHIFT
            assert preview.GetKeyCode() == wx.WXK_RETURN
            assert popup.GetMenuItems()[3].IsSeparator()
            captured.append({k for k in actions if items[ui.captions[k]].IsEnabled()})
            if command:
                assert command in captured[-1]
                item = items[ui.captions[command]]
                popup.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

        with monkeypatch.context() as patch:
            patch.setattr(table, "PopupMenu", capture)
            event = wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId())
            event.SetEventObject(table)
            ui.context(event)
            pump(app, lambda: bool(captured), timeout=15)
        return captured[0]

    reviews = []

    def cancel_preview(dialog):
        reviews.append(dialog.run)
        return wx.ID_CANCEL

    def preview_shortcut():
        processed = []
        with keyboard_modifiers(
            (
                win32con.VK_CONTROL,
                win32con.VK_LCONTROL,
                win32con.VK_SHIFT,
                win32con.VK_LSHIFT,
            )
        ):
            post_key(table, win32con.VK_RETURN)
            after_native_messages(lambda: processed.append(True))
            # The worker can become idle while the modal dry-run is still open.
            pump(
                app,
                lambda: (
                    bool(processed)
                    and ui.preview_dialog is None
                    and not ui.preparing
                    and not owner.busy
                ),
                timeout=30,
            )

    try:
        assert menu(first) == {"enqueue", "start", "run_now"}
        with monkeypatch.context() as patch:
            patch.setattr(TransferReviewDialog, "ShowModal", cancel_preview)
            table.Select(1)
            assert ui.view.selected() is None
            preview_shortcut()
            assert not reviews and not ui.queue.pending and not view.snapshot.entries
            table.Select(1, False)
            preview_shortcut()
            assert (
                len(reviews) == 1 and reviews[0].preview and reviews[0].profile == first
            )
            assert not service.active() and not view.snapshot.entries
            assert not (state.root / "one" / "data.bin").exists()
        assert not view.snapshot.paused
        processed = []
        with keyboard_modifiers((win32con.VK_CONTROL, win32con.VK_LCONTROL)):
            post_key(table, win32con.VK_RETURN)
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        pump(app, lambda: view.direct_count == 1, timeout=20)
        assert view.rows[0].profile == first and not view.snapshot.manual
        assert menu(first) == menu(conflict) == {"enqueue"}
        if not owner.busy:
            ui.reload()
        assert owner.busy and owner.background
        assert menu(second) == {"enqueue", "run_now"}
        click(view.pause)
        pump(app, lambda: view.snapshot.paused and not owner.busy)
        assert menu(second) == {"enqueue", "run_now"}
        monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_NO)
        assert menu(conflict, "enqueue") == {"enqueue"}
        pump(app, lambda: len(view.snapshot.manual) == 1 and not owner.busy)
        view.table.Select(1)
        pending = view.selected()
        assert pending.profile == conflict
        assert menu(second, "run_now") == {"run_now", "enqueue"}
        pump(
            app,
            lambda: (
                view.direct_count == 2
                and not owner.busy
                and all(r.metrics.bytes for r in view.runs.values())
            ),
            timeout=25,
        )
        assert menu(second) == {"enqueue"}
        assert view.selected() == pending and view.table.GetFirstSelected() == 2
        assert view.snapshot.paused and not view.snapshot.active_entries
        assert all(view.table.GetItemText(i, 4) for i in (0, 1))
        assert view.table.GetItemText(0, 7) != view.table.GetItemText(2, 7)
        frame.notebook.SetSelection(frame.notebook.FindPage(view))
        view.table.Select(0)
        view.table.Focus(0)
        opened = []
        monkeypatch.setattr(ui.history, "show", opened.append)
        click(view.details)
        assert opened == [view.rows[0]]
        ui.queue.key("remove")
        assert not ui.queue.pending and view.snapshot.manual == (pending,)
        monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_YES)
        context_command(monkeypatch, view.table, ui.queue.captions["cancel"])
        pump(app, lambda: view.direct_count == 1 and not owner.busy, timeout=20)
        assert view.rows[0].profile == second and view.rows[1] == pending
        assert not service.cancel.is_set() and not state.errors
        ui.queue.invoke("cancel", view.rows[0])
        pump(app, lambda: view.rows == (pending,) and not owner.busy, timeout=20)
        assert state.read_on_worker(service.queue.store.load).entries == (pending,)
    finally:
        if service.active():
            ui.scheduling.pause()
            service.cancel.set()
            ui.next_poll = 0
            pump(app, lambda: not service.active() and not owner.busy, timeout=20)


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
        return service

    service = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service)
    view = frame.transfer_queue
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    ui.reload()
    try:
        pump(app, lambda: ui.loaded and not owner.busy)
        ui.view.table.Select(0)
        ui.view.table.Focus(0)
        assert ui.availability()["run_now"]
        context_command(monkeypatch, ui.view.table, ui.captions["enqueue"])
        frame.notebook.SetSelection(frame.notebook.FindPage(view))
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
        details = []
        monkeypatch.setattr(ui.history, "profile_details", lambda: details.append(True))
        monkeypatch.setattr(owner.desktop, "exit", lambda: exits.append(True))
        monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_NO)
        with keyboard_modifiers():
            post_key(ui.view.table, win32con.VK_RETURN)
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        assert details == [True]
        processed.clear()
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
        assert not ui.queue.pending and view.snapshot.entries == (running,)
        processed.clear()
        with keyboard_modifiers((win32con.VK_CONTROL, win32con.VK_LCONTROL)):
            post_key(ui.view.table, win32con.VK_RETURN)
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        assert not ui.preparing and not ui.queue.pending
        assert view.snapshot.entries == (running,)
        processed.clear()
        with keyboard_modifiers((win32con.VK_SHIFT, win32con.VK_LSHIFT)):
            post_key(ui.view.table, win32con.VK_RETURN)
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        assert ui.queue.pending or len(view.snapshot.entries) == 2, (
            ui.availability(),
            state.errors,
        )
        pump(app, lambda: not ui.queue.pending and len(view.snapshot.entries) == 2)
        assert details == [True] and view.snapshot.paused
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
        monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_YES)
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
