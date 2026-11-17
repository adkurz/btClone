"""Native direct and reviewed transfers alongside an owned WinFsp mount."""

import threading
from dataclasses import replace
from pprint import pformat
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_direct_and_reviewed_transfers_keep_the_live_mount(native_mount, monkeypatch):
    state, owner = native_mount, native_mount.owner
    mounts, frame, app = state.mounts, owner.frame, state.app
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    ui.next_poll = float("inf")
    state.read_on_worker(
        lambda: state.remotes.begin(
            "transferroot", "alias", {"remote": str(state.backend)}
        )
    )
    remote = state.read_on_worker(
        lambda: next(r for r in state.remotes.list() if r.name == "transferroot")
    )
    mount = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "parallel mount",
        target="auto",
    )
    state.read_on_worker(lambda: mounts.save(mount))
    observation = state.read_on_worker(lambda: mounts.start(mount.profile_id))
    assert observation.ready
    process = mounts.processes[mount.profile_id]
    pid, context, cache = process.process.pid, process.context, process.cache
    original_config = state.read_on_worker(lambda: state.config.repository.active())
    state.read_on_worker(
        lambda: (state.backend / "payload.txt").write_bytes(b"parallel mount payload")
    )
    profile = TransferProfile.new(
        remote.config_id,
        "parallel transfer",
        Endpoint("", remote.remote_id),
        Endpoint(str(state.root / "output")),
    )
    state.read_on_worker(lambda: service.save(profile))
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    ui.view.table.Select(0)
    ui.view.table.SetFocus()
    pump(app, lambda: wx.Window.FindFocus() == ui.view.table)
    gui_thread = threading.get_ident()
    reviewed = []

    def review(*args):
        assert threading.get_ident() == gui_thread
        assert ui.current.preview and ui.current.state == TransferState.REVIEW
        reviewed.append(ui.current.run_id)
        return True

    monkeypatch.setattr("btclone.ui.transfer_controller.confirm_transfer", review)
    monkeypatch.setattr(
        wx,
        "MessageDialog",
        lambda *args, **kwargs: pytest.fail("Unexpected confirmation"),
    )

    def wait_for_success(previous=""):
        pump(
            app,
            lambda: (
                not owner.busy
                and ui.current is not None
                and ui.current.run_id != previous
                and not ui.current.preview
                and ui.current.state == TransferState.SUCCEEDED
            ),
            timeout=30,
        )
        return ui.current.run_id

    action = frame.actions["transfer_run"]
    assert frame.GetMenuBar().IsEnabled(action)
    assert frame.ProcessWindowEvent(wx.CommandEvent(wx.EVT_MENU.typeId, action))
    downloaded = wait_for_success()
    assert not reviewed
    assert (
        state.read_on_worker(
            lambda: (state.root / "output" / "payload.txt").read_bytes()
        )
        == b"parallel mount payload"
    )
    assert state.read_on_worker(lambda: process.alive())
    assert (
        process.process.pid == pid
        and process.context is context
        and process.cache == cache
    )
    assert (
        state.read_on_worker(lambda: state.config.repository.active())
        == original_config
    )
    assert wx.Window.FindFocus() == ui.view.table, pformat(focus_state(ui.view.table))

    # Upload through the same remote while its original mount remains alive.
    upload = replace(
        profile,
        source=profile.destination,
        destination=Endpoint("uploaded", remote.remote_id),
    )
    state.read_on_worker(lambda: service.save(upload))
    ui.reload()
    pump(app, lambda: not owner.busy)
    ui.start()
    uploaded = wait_for_success(downloaded)
    assert len(reviewed) == 1
    assert (
        state.read_on_worker(
            lambda: (state.backend / "uploaded" / "payload.txt").read_bytes()
        )
        == b"parallel mount payload"
    )
    assert state.read_on_worker(lambda: process.alive()) and process.process.pid == pid

    history = state.read_on_worker(service.history)
    assert {r.run_id for r in history if r.preview} == set(reviewed)
    assert {r.run_id for r in history if not r.preview} == {downloaded, uploaded}

    def protected():
        with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
            state.config.require_quiescent()

    state.read_on_worker(protected)
    stopped = state.read_on_worker(
        lambda: mounts.stop(mount.profile_id, writers_closed=True)
    )
    assert not stopped.ready and not mounts.active()
    ui.run()
    wait_for_success(uploaded)
    assert len(reviewed) == 1
    assert len([r for r in state.read_on_worker(service.history) if not r.preview]) == 3
    assert not state.errors
    assert wx.Window.FindFocus() == ui.view.table, pformat(focus_state(ui.view.table))
