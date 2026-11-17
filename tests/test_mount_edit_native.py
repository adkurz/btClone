"""Stopped profile edits queue behind real observation without affecting a live mount."""

import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
import wx
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_mount_recovery_integration import idle
from test_native import pump

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.infrastructure.mount_targets import free_drive_letters
from btclone.ui.mount_form import MountForm


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize(
    "source,mode,language",
    [
        pytest.param(source, mode, language, id=f"{source}-{mode}-{language}")
        for source, mode, language in UI_CASES
    ],
)
def test_edit_stopped_profile_queues_behind_live_observation(native_mount, monkeypatch):
    state = native_mount
    owner, service, app = state.owner, state.mounts, state.app
    ui, frame = owner.mounts, owner.frame
    worker = state.read_on_worker
    remote = worker(service.remotes.list)[0]
    running = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "running",
        str(state.backend),
        "auto",
    )
    worker(lambda: service.save(running))
    assert worker(lambda: service.start(running.profile_id)).ready
    process = service.processes[running.profile_id]
    # Keep the real fixed-letter editor check. The live automatic mount has
    # already claimed a letter, so take the stopped profile's choice afterward.
    stopped = replace(
        running,
        profile_id=str(uuid4()),
        name="stopped",
        target=worker(free_drive_letters)[0],
    )
    worker(lambda: service.save(stopped))
    pid = process.process.pid
    original = worker(
        lambda: (
            service.store.previous(running.profile_id),
            Path(state.config.repository.active().path).read_bytes(),
        )
    )
    ui.reload(select=stopped.profile_id)
    pump(app, lambda: not owner.busy)

    entered, release = threading.Event(), threading.Event()
    modal = MountForm.ShowModal
    editors = []

    def edit(dialog):
        editors.append(dialog)
        assert dialog.fields["name"].GetValue() == stopped.name
        dialog.fields["name"].ChangeValue("edited while another mount runs")
        dialog.fields["subpath"].ChangeValue(str(state.backend / "next"))

        def save_when_ready():
            if dialog.drive.pending is None:
                dialog.save(wx.CommandEvent())
            else:
                wx.CallLater(10, save_when_ready)

        wx.CallAfter(save_when_ready)
        deadline = wx.CallLater(8000, dialog.EndModal, wx.ID_CANCEL)
        try:
            return modal(dialog)
        finally:
            deadline.Stop()

    def observe():
        entered.set()
        if not release.wait(10):
            raise RuntimeError("observation gate timed out")
        return ui.observe()

    def dispatch(menu):
        item = next(
            item
            for item in menu.GetMenuItems()
            if item.GetItemLabel() == ui.captions["edit"]
        )
        assert item.IsEnabled()
        assert menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

    monkeypatch.setattr(MountForm, "ShowModal", edit)
    monkeypatch.setattr(frame.mounts.table, "PopupMenu", dispatch)
    try:
        owner.submit(observe, ui.observed, "mount", background=True)
        pump(app, entered.is_set)
        assert owner.busy and owner.background
        ui.context(wx.ContextMenuEvent())
        assert bool(owner.after_background) and not editors
    finally:
        release.set()
        # The free-letter query keeps the modal open across timer ticks. Wait
        # for its saved row, not the idle gap immediately before the modal.
        pump(
            app,
            lambda: (
                not owner.busy
                and any(
                    p.name == "edited while another mount runs"
                    for p in frame.mounts.rows
                )
            ),
        )
    assert len(editors) == 1 and not state.errors
    saved = next(
        p for p in worker(service.profiles) if p.profile_id == stopped.profile_id
    )
    assert saved == replace(
        stopped,
        name="edited while another mount runs",
        subpath=str(state.backend / "next"),
    )
    assert worker(lambda: service.store.previous(stopped.profile_id)) is None
    assert service.processes[running.profile_id] is process
    assert process.process.pid == pid
    assert worker(process.filesystem_ready)
    assert (
        worker(
            lambda: (
                service.store.previous(running.profile_id),
                Path(state.config.repository.active().path).read_bytes(),
            )
        )
        == original
    )

    def reject_running_edit():
        with pytest.raises(OperationError) as error:
            service.save(replace(running, name="must remain unchanged"))
        assert error.value.issue == Issue.MOUNT_BUSY
        assert running in service.profiles()

    worker(reject_running_edit)
    assert wx.Window.FindFocus() == frame.mounts.table
    worker(lambda: idle(service, running.profile_id))
    result = worker(lambda: service.stop(running.profile_id, writers_closed=True))
    assert result.state == MountState.STOPPED and result.issue == Issue.NONE
