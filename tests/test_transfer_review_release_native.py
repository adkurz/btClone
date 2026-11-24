"""Real cancelled manual reviews release the worker for automatic schedules."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
import win32con
import wx
from native_keyboard_helpers import keyboard_modifiers, post_key
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState
from btclone.domain.transfer_preview import PreviewQuery
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_review_dialog import TransferReviewDialog


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "action,source,mode",
    [
        ("button", ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT),
        ("escape", ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.ENCRYPTED),
        ("close", ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.PLAINTEXT),
    ],
)
def test_cancelled_native_review_allows_another_scheduled_profile(
    native_mount, monkeypatch, action
):
    state, owner = native_mount, native_mount.owner
    gui_thread = threading.get_ident()
    instant = datetime.now(UTC)
    payload = b"isolated manual cancellation and scheduled copy"
    manual_target, automatic_target = (
        state.root / "cancelled-target",
        state.root / "scheduled-target",
    )

    def setup():
        (state.backend / "payload.txt").write_bytes(payload)
        binding = state.config.verified_active()
        service = TransferService(state.config)
        manual = TransferProfile.new(
            binding.config_id,
            "manual review",
            Endpoint(str(state.backend)),
            Endpoint(str(manual_target)),
        )
        automatic = TransferProfile.new(
            binding.config_id,
            "independent schedule",
            manual.source,
            Endpoint(str(automatic_target)),
        )
        for profile in (manual, automatic):
            service.save(profile)
        scheduler = Scheduler(service)
        scheduler.save(
            Schedule(
                automatic,
                binding.source,
                binding.path,
                binding.cwd,
                binding.location_context,
                automatic_run=True,
                state=ScheduleState.ENABLED,
            ),
            instant,
        )
        original_revoke = service.revoke_review

        def revoke(identity):
            assert threading.get_ident() != gui_thread
            return original_revoke(identity)

        monkeypatch.setattr(service, "revoke_review", revoke)
        return service, scheduler, manual, automatic

    service, scheduler, manual, automatic = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    ui.next_poll = float("inf")
    ui.reload()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    owner.frame.notebook.SetSelection(owner.frame.notebook.FindPage(ui.view))
    index = next(i for i, p in enumerate(ui.view.rows) if p == manual)
    ui.view.table.Select(index)
    ui.view.table.SetFocus()
    state.app.Yield()
    errors, reviews = [], []
    original_modal = TransferReviewDialog.ShowModal

    def show(dialog):
        def cancel():
            try:
                assert dialog.IsModal() and service.review is not None
                reviews.append(dialog.run.run_id)
                assert dialog.run.profile == manual
                if action == "close":
                    dialog.Close()
                elif action == "escape":
                    assert wx.Window.FindFocus() == dialog.summary
                    post_key(dialog.summary, win32con.VK_ESCAPE)
                else:
                    dialog.cancel.GetEventHandler().ProcessEvent(
                        wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_CANCEL)
                    )
            except BaseException as exc:
                errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        def timed_out():
            errors.append(
                AssertionError(f"{action} did not dismiss the transfer review")
            )
            dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(cancel)
        timeout = wx.CallLater(8000, timed_out)
        try:
            with keyboard_modifiers():
                return original_modal(dialog)
        finally:
            timeout.Stop()

    monkeypatch.setattr(TransferReviewDialog, "ShowModal", show)
    ui.start()
    pump(state.app, lambda: not owner.busy and not ui.preparing)
    ui.next_poll = float("inf")
    assert not errors, errors
    assert len(reviews) == 1
    assert service.review is None and not service.active() and not ui.review_id
    assert wx.Window.FindFocus() == ui.view.table

    def inspect_and_dispatch():
        assert not manual_target.exists() and not automatic_target.exists()
        assert service.preview_page(reviews[0], PreviewQuery()).complete
        assert all(r.preview for r in service.history())
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(reviews[0], confirmed=True)
        return scheduler.tick(instant + timedelta(hours=2))

    started = state.read_on_worker(inspect_and_dispatch)
    ui.next_poll = 0
    try:
        assert started.profile == automatic and started.state == TransferState.RUNNING
        assert not started.preview
        pump(
            state.app,
            lambda: (
                not owner.busy
                and scheduler.current is None
                and ui.current is not None
                and ui.current.state == TransferState.SUCCEEDED
            ),
            timeout=45,
        )
        ui.next_poll = float("inf")

        def completed():
            assert not manual_target.exists()
            assert (automatic_target / "payload.txt").read_bytes() == payload
            assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
            assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED

        state.read_on_worker(completed)
        assert not state.errors
    finally:
        if service.active():
            service.cancel.set()
            ui.next_poll = 0
            pump(state.app, lambda: not service.active() and not owner.busy)
        ui.next_poll = float("inf")
