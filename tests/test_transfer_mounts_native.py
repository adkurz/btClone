"""Real WinFsp mount plus native transfer consent across all source modes."""

import threading
from dataclasses import replace
from pprint import pformat
from types import SimpleNamespace
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
def test_live_mount_requires_yes_each_time_and_stopped_mount_needs_no_warning(
    native_mount, monkeypatch
):
    state, owner = native_mount, native_mount.owner
    mounts, frame, app = state.mounts, owner.frame, state.app
    gui_thread = threading.get_ident()
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    mounts.transfer_workloads = service.active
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
        "consent mount",
        "",
        str(state.root / "mounted"),
    )
    state.read_on_worker(lambda: mounts.save(mount))
    observation = state.read_on_worker(lambda: mounts.start(mount.profile_id))
    assert observation.ready
    process = mounts.processes[mount.profile_id]
    pid, cache = process.process.pid, process.context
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
    app.Yield()
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer", lambda *a: True
    )
    answer, warnings = wx.ID_NO, []

    def message_dialog(parent, message, title, style):
        assert threading.get_ident() == gui_thread
        assert title == owner._("Transfer while mounts are running")
        assert "pending mount uploads" in message or "ausstehend" in message
        assert style & wx.YES_NO and style & wx.NO_DEFAULT and style & wx.ICON_WARNING
        assert parent == frame
        warnings.append(message)
        return SimpleNamespace(ShowModal=lambda: answer, Destroy=lambda: None)

    monkeypatch.setattr(wx, "MessageDialog", message_dialog)
    original_check = service.running_mounts

    def checked():
        assert threading.get_ident() != gui_thread
        return original_check()

    monkeypatch.setattr(service, "running_mounts", checked)

    ui.start()
    pump(app, lambda: not owner.busy and not ui.preparing)
    assert len(warnings) == 1
    assert not state.read_on_worker(lambda: (state.root / "output").exists())
    assert all(r.preview for r in state.read_on_worker(service.history))
    assert wx.Window.FindFocus() == ui.view.table, pformat(focus_state(ui.view.table))

    answer = wx.ID_YES
    ui.start()
    pump(app, lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED)
    assert len(warnings) == 2
    assert (
        state.read_on_worker(
            lambda: (state.root / "output" / "payload.txt").read_bytes()
        )
        == b"parallel mount payload"
    )
    assert state.read_on_worker(lambda: process.alive())
    assert process.process.pid == pid and process.context == cache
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
    pump(app, lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED)
    assert len(warnings) == 3
    assert (
        state.read_on_worker(
            lambda: (state.backend / "uploaded" / "payload.txt").read_bytes()
        )
        == b"parallel mount payload"
    )
    assert state.read_on_worker(lambda: process.alive()) and process.process.pid == pid

    answer = wx.ID_NO
    ui.start()
    pump(app, lambda: not owner.busy and not ui.preparing)
    assert len(warnings) == 4  # Yes was not persisted or reused.
    assert len([r for r in state.read_on_worker(service.history) if not r.preview]) == 2

    def protected():
        with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
            state.config.require_quiescent()

    state.read_on_worker(protected)
    stopped = state.read_on_worker(
        lambda: mounts.stop(mount.profile_id, writers_closed=True)
    )
    assert not stopped.ready and not mounts.active()
    assert not state.read_on_worker(service.running_mounts)
    ui.start()
    pump(app, lambda: not owner.busy and ui.current.state == TransferState.SUCCEEDED)
    assert len(warnings) == 4
    assert len([r for r in state.read_on_worker(service.history) if not r.preview]) == 3
    assert not state.errors
    assert wx.Window.FindFocus() == ui.view.table, pformat(focus_state(ui.view.table))
