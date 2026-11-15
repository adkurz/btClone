"""Native timer delivery with slow real mount checks and real transfer children."""

import threading
import time
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import create_autospec
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_foreground_queue_native import queued_owner as queued_owner
from test_native import app as app
from test_native import pump
from test_transfers import profile as transfer_profile
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, Language, NotificationMode, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController, TransferReadback


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_force_stop_terminates_owned_mount_while_status_worker_is_blocked(
    native_mount, monkeypatch
):
    state = native_mount
    owner, ui = state.owner, state.owner.mounts
    remote = next(r for r in state.remotes.list() if r.name == "disk")
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "blocked status",
        str(state.backend),
        "auto",
        automatic_recovery=True,
    )
    identity = profile.profile_id

    def start():
        state.mounts.save(profile)
        assert state.mounts.start(identity).ready
        process = state.mounts.processes[identity]
        cached = process.cache / "retained.txt"
        cached.write_bytes(b"retain me")
        return process, cached, state.mounts.store.previous(identity)

    process, cached, retained = state.read_on_worker(start, timeout=30)
    assert retained and process.process is not None
    ui.reload()
    pump(state.app, lambda: not owner.busy and ui.view.rows == (profile,))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    entered, release = threading.Event(), threading.Event()

    def blocked(*args, **kwargs):
        entered.set()
        assert release.wait(12)
        raise OperationError(Issue.RC)

    monkeypatch.setattr(process, "call", blocked)
    ui.next_poll = 0
    try:
        pump(state.app, entered.is_set)
        assert owner.busy and owner.background
        actions = owner.frame.actions
        menu = owner.frame.GetMenuBar()
        owner.frame.ProcessEvent(
            wx.MenuEvent(wx.EVT_MENU_OPEN.typeId, menu=owner.frame.mount_menu)
        )
        for action in ("force", "details", "stop", "resolve"):
            assert menu.IsEnabled(actions["mount_" + action])

        reviewed = []

        def review(dialog):
            text = next(w for w in dialog.GetChildren() if isinstance(w, wx.TextCtrl))
            reviewed.append(text.GetValue().split("\n\n", 1)[0])

        with monkeypatch.context() as patch:
            patch.setattr(wx.Dialog, "ShowModal", review)
            owner.frame.ProcessEvent(
                wx.CommandEvent(wx.EVT_MENU.typeId, actions["mount_resolve"])
            )
        (summary,) = reviewed
        assert "status check is still in progress" in summary
        assert "rclone may still be writing data or uploading files" in summary
        assert owner.busy and process.alive()
        owner.frame.ProcessEvent(
            wx.CommandEvent(wx.EVT_MENU.typeId, actions["mount_force"])
        )
        pump(state.app, lambda: not process.alive(), timeout=4)
        assert owner.busy and not release.is_set()
        assert state.mounts.active()  # Only the serial worker reconciles ownership.
    finally:
        release.set()
    pump(
        state.app,
        lambda: ui.view.observations[identity].state == MountState.STOPPED,
        timeout=10,
    )

    def verify():
        observation = ui.view.observations[identity]
        assert observation.pid is None and observation.retained
        assert not state.mounts.active() and not state.mounts.supervisor.pending()
        assert not state.mounts.supervisor.store.read(identity).desired
        assert state.mounts.store.previous(identity) == retained
        assert cached.read_bytes() == b"retain me"

    state.read_on_worker(verify)
    assert not state.errors


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_transfer_selection_during_background_work_regains_start_without_refocusing(
    app,
    queued_owner,
    monkeypatch,
):
    owner = queued_owner
    frame = owner.frame
    profile = transfer_profile()
    service = create_autospec(TransferService, instance=True, spec_set=True)
    service.active.return_value = False
    service.take_configuration_view.return_value = None
    owner.remotes = SimpleNamespace(
        ready=True, config_id=profile.config_id, enable=lambda: None
    )
    owner.transfers = ui = TransferController(owner, service)
    ui.next_poll = float("inf")
    ui.render(TransferReadback(profiles=(profile,), history=(), latest=()))
    table = frame.transfers.table
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    table.SetFocus()
    app.Yield()
    started, release = threading.Event(), threading.Event()
    completed, errors = [], []
    monkeypatch.setattr(owner, "error", errors.append)

    def background():
        started.set()
        assert release.wait(5), "Background test work was not released"

    try:
        assert wx.Window.FindFocus() == table, focus_state(table)
        owner.submit(background, completed.append, "desktop", background=True)
        pump(app, started.is_set)
        table.Select(0)
        assert frame.transfers.selected() == profile
        assert not frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
        release.set()
        pump(app, lambda: bool(completed or errors) and not owner.busy)
        assert completed == [None] and not errors
        assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
        assert wx.Window.FindFocus() == table, focus_state(table)
    finally:
        release.set()
        pump(app, lambda: not owner.busy)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
@pytest.mark.parametrize("cancelled", [False, True])
def test_slow_mount_checks_allow_transfer_completion_and_cancel(
    native_mount, monkeypatch, cancelled
):
    state, gui_thread = native_mount, threading.get_ident()
    owner, app = state.owner, state.app
    payload = b"bounded parallel copy\n" if not cancelled else b"p" * (8 * 1024 * 1024)

    def setup():
        remote = next(r for r in state.remotes.list() if r.name == "disk")
        profile = MountProfile(
            str(uuid4()),
            remote.config_id,
            remote.remote_id,
            "slow status mount",
            str(state.backend),
            "auto",
        )
        state.mounts.save(profile)
        assert state.mounts.start(profile.profile_id).ready
        service = TransferService(state.config)
        source, destination = state.root / "source", state.root / "destination"
        source.mkdir()
        (source / "payload.txt").write_bytes(payload)
        transfer = replace(
            TransferProfile.new(
                remote.config_id,
                "parallel copy",
                Endpoint(str(source)),
                Endpoint(str(destination)),
            ),
            bandwidth=1024 if cancelled else 0,
        )
        service.save(transfer)
        service.preview(transfer.profile_id)
        review = wait(service)
        assert review.state == TransferState.REVIEW
        run = service.execute(review.run_id, confirmed=True, mounts_confirmed=True)
        return service, run, source, destination, profile.profile_id

    # Preparation bundles mount preflight, config/helper reads, preview and
    # explicit start. Its budget is separate from the supervision deadline.
    service, run, source, destination, mount_id = state.read_on_worker(
        setup, timeout=45
    )
    owner.transfers = ui = TransferController(owner, service)
    ui.next_poll = float("inf")
    owner.service.settings = replace(
        owner.service.settings, notifications=NotificationMode.QUIET
    )
    started = threading.Event()
    original_observe = owner.mounts.observe
    original_poll = service.poll
    calls = []

    def slow_observe():
        assert threading.get_ident() != gui_thread
        calls.append("mount")
        started.set()
        time.sleep(2.1)  # Longer than the two-second mount dispatch interval.
        return original_observe()

    def checked_poll():
        assert threading.get_ident() != gui_thread
        calls.append("transfer")
        return original_poll()

    monkeypatch.setattr(owner.mounts, "observe", slow_observe)
    monkeypatch.setattr(service, "poll", checked_poll)
    owner.frame.notebook.SetSelection(
        owner.frame.notebook.FindPage(owner.frame.activity)
    )
    owner.frame.activity_text.SetFocus()
    app.Yield()
    focused = wx.Window.FindFocus()
    assert focused == owner.frame.activity_text, focus_state(owner.frame.activity_text)
    owner._poll_transfers_first = False
    owner.mounts.next_poll = ui.next_poll = 0.0
    try:
        pump(app, started.is_set, timeout=10)
        if cancelled:
            ui.cancel()
            assert service.cancel.is_set()
        expected = TransferState.CANCELLED if cancelled else TransferState.SUCCEEDED
        pump(
            app,
            lambda: (
                ui.current is not None
                and ui.current.run_id == run.run_id
                and ui.current.state == expected
            ),
            timeout=25,
        )
        assert calls[:2] == ["mount", "transfer"]
        assert wx.Window.FindFocus() == focused, focus_state(focused)

        def verify():
            assert (source / "payload.txt").read_bytes() == payload
            if not cancelled:
                assert (destination / "payload.txt").read_bytes() == payload
            assert service.history()[0].state == expected
            assert state.mounts.processes[mount_id].alive()

        state.read_on_worker(verify)
        assert not state.errors and not service.active()
    finally:
        owner.mounts.next_poll = ui.next_poll = float("inf")
        pump(app, lambda: not owner.busy, timeout=15)
        if service.active():
            service.cancel.set()
            state.read_on_worker(lambda: wait(service))
