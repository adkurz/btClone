"""Duplicate saved profiles through native menus and the existing editors."""

from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import wx
from native_context_helpers import context_command
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import app as app
from test_native import pump

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Language
from btclone.domain.mounts import PRESETS, MountMode, MountProfile
from btclone.domain.remotes import Remote
from btclone.domain.scheduling import Schedule, ScheduleState, Trigger
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.localization import Translation
from btclone.ui.mount_form import MountForm
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_endpoint import TransferInputError
from btclone.ui.transfer_form import TransferForm

pytestmark = pytest.mark.native


@pytest.mark.parametrize("target", ["D:", r"C:\parent\old"])
def test_duplicate_suggests_another_target(app, monkeypatch, target):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    draft = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "New", target=target
    )
    monkeypatch.setattr(
        "btclone.ui.mount_drive_choice.free_drive_letters", lambda: ("D:", "E:", "F:")
    )
    form = MountForm(
        None,
        Translation(Language.ENGLISH),
        (remote,),
        draft,
        copy_targets=(target, "E:"),
    )
    try:
        if target == "D:":
            pump(app, lambda: form.drive.pending is None)
            assert form.drive.value() == "F:"
            expected = "F:"
        else:
            assert form.folder_path() == r"C:\parent\New"
            form.fields["name"].SetValue("Updated")
            assert form.folder_path() == r"C:\parent\Updated"
            form.fields["folder_name"].SetValue("Chosen")
            form.fields["name"].SetValue("Final")
            expected = r"C:\parent\Chosen"
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        assert form.result.target == expected
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.parametrize("browse", [False, True], ids=["typed", "picked"])
def test_duplicate_folder_suggestion_tracks_parent_until_edited(
    app, monkeypatch, browse
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    draft = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "New", target=r"C:\one\old"
    )
    form = MountForm(
        None,
        Translation(Language.ENGLISH),
        (remote,),
        draft,
        copy_targets=(draft.target, r"C:\two\New", r"C:\two\New (2)"),
    )
    picker = Mock()
    picker.ShowModal.return_value = wx.ID_OK
    monkeypatch.setattr(wx, "DirDialog", Mock(return_value=picker))

    def change_parent(path):
        if browse:
            picker.GetPath.return_value = path
            form.browse(wx.CommandEvent())
        else:
            form.fields["parent_folder"].SetValue(path)

    try:
        assert form.folder_path() == r"C:\one\New"
        change_parent(r"C:\two" if browse else " C:\\two ")
        assert form.folder_path() == r"C:\two\New (3)"
        change_parent(r"C:\one")
        assert form.folder_path() == r"C:\one\New"
        form.fields["folder_name"].SetValue("Chosen")
        change_parent(r"C:\two")
        assert form.folder_path() == r"C:\two\Chosen"
    finally:
        form.Destroy()
        app.Yield()


def test_manual_copy_requires_choice_if_only_saved_letter_is_free(app, monkeypatch):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    draft = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "New", target="D:"
    )
    monkeypatch.setattr(
        "btclone.ui.mount_drive_choice.free_drive_letters", lambda: ("D:",)
    )
    form = MountForm(
        None, Translation(Language.ENGLISH), (remote,), draft, copy_targets=("D:",)
    )
    try:
        pump(app, lambda: form.drive.pending is None)
        assert form.target_type.GetSelection() == 1
        assert form.drive.choice.GetSelection() == wx.NOT_FOUND
        with pytest.raises(ValueError):
            form.drive.value()
        form.drive.choice.SetSelection(0)
        assert form.drive.value() == "D:"
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.parametrize("limits", [{}, {"bandwidth": 1024, "max_delete": 7}])
def test_edited_duplicate_preserves_each_inherited_limit(app, rclone_defaults, limits):
    # Explicit values can be identical to the defaults shown for inherited limits.
    draft = TransferProfile(
        str(uuid4()),
        str(uuid4()),
        "Copy",
        Endpoint(r"C:\source"),
        Endpoint(r"C:\destination"),
        kind=TransferKind.SYNC,
        **limits,
    )
    defaults = replace(rclone_defaults, bandwidth=1024, max_delete=7)
    form = TransferForm(
        None,
        Translation(Language.ENGLISH),
        draft.config_id,
        (),
        draft,
        defaults=defaults,
        duplicate=True,
    )
    try:
        form.fields["destination"].ChangeValue(r"C:\other")
        edited = replace(draft, destination=Endpoint(r"C:\other"))
        assert form.collect() == edited
        for key, value in (
            ("bandwidth", 0),
            ("transfers", 2),
            ("checkers", 6),
            ("max_delete", -1),
        ):
            field = form.fields[key]
            field.ChangeValue("")
            with pytest.raises(TransferInputError) as error:
                form.collect()
            assert error.value.control == field
            field.ChangeValue(str(value))
            assert form.collect() == replace(edited, **{key: value})
            field.ChangeValue(str(getattr(defaults, key)))
            assert form.collect() == edited

        form.kind.SetSelection(form.operations.index(TransferKind.COPY))
        form.update_kind()
        assert form.collect() == replace(edited, kind=TransferKind.COPY)
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_native_duplicate_profiles_preserve_settings_and_isolate_state(
    native_mount, monkeypatch
):
    state = native_mount
    owner, worker = state.owner, state.read_on_worker
    frame = owner.frame
    remote = frame.remotes.rows[0]
    original = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Music",
        subpath="Albums",
        mode=MountMode.NETWORK,
        automount=True,
        automatic_recovery=True,
        cache_root=str(state.root / "cache"),
        vfs=replace(PRESETS["general"], write_back_s=42),
    )
    worker(lambda: state.mounts.save(original))
    owner.mounts.render(((original,), ()))
    frame.mounts.table.Select(0)
    frame.mounts.table.Focus(0)
    names = []

    def accept(dialog):
        names.append(dialog.fields["name"].GetStringSelection())
        wx.CallAfter(dialog.save, wx.CommandEvent())
        timer = wx.CallLater(12000, dialog.EndModal, wx.ID_CANCEL)
        try:
            return wx.Dialog.ShowModal(dialog)
        finally:
            timer.Stop()

    monkeypatch.setattr(MountForm, "ShowModal", accept)
    context_command(monkeypatch, frame.mounts.table, owner.mounts.captions["duplicate"])
    pump(
        state.app,
        lambda: not owner.busy and (len(frame.mounts.rows) == 2 or state.errors),
    )
    assert not state.errors
    copy = frame.mounts.selected()
    assert copy.profile_id != original.profile_id and copy.target == "auto"
    assert copy == replace(original, profile_id=copy.profile_id, name="Copy of Music")
    assert set(worker(state.mounts.profiles)) == {copy, original}
    assert not state.mounts.active()

    transfer = TransferProfile(
        str(uuid4()),
        remote.config_id,
        "Archive",
        Endpoint(str(state.backend)),
        Endpoint(str(state.root / "destination")),
        kind=TransferKind.BISYNC,
        includes=("*.txt", "*.log"),
        excludes=("test/**",),
        bandwidth=123,
        transfers=3,
        checksum=True,
        backup=Endpoint(str(state.root / "backup")),
        source_backup=Endpoint(str(state.root / "other-backup")),
        bisync=BisyncOptions(max_delete=7, conflict_resolve="newer", check_access=True),
    )

    def setup():
        service = TransferService(state.config)
        service.save(transfer)
        scheduler = Scheduler(service)
        binding = state.config.verified_active()
        scheduler.save(
            Schedule(
                transfer,
                binding.source,
                binding.path,
                binding.cwd,
                binding.location_context,
                trigger=Trigger.LOGIN,
                state=ScheduleState.ENABLED,
            )
        )
        return service, scheduler

    service, scheduler = worker(setup)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    ui.next_poll = ui.scheduling.next_poll = float("inf")
    ui.reload()
    pump(state.app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    frame.transfers.select_profile(transfer.profile_id)
    monkeypatch.setattr(TransferForm, "ShowModal", accept)
    context_command(monkeypatch, frame.transfers.table, ui.captions["duplicate"])
    pump(
        state.app,
        lambda: not owner.busy and (len(frame.transfers.rows) == 2 or state.errors),
        timeout=18,
    )
    assert not state.errors
    draft = frame.transfers.selected()
    assert draft.profile_id != transfer.profile_id
    assert draft == replace(
        transfer, profile_id=draft.profile_id, name="Copy of Archive"
    )
    assert names == [copy.name, draft.name]
    assert set(worker(service.profiles)) == {transfer, draft}
    schedules = {s.schedule_id: s for s in worker(scheduler.store.schedules)}
    assert schedules[transfer.profile_id].state == ScheduleState.ENABLED
    assert schedules[draft.profile_id].state == ScheduleState.DISABLED
    assert schedules[draft.profile_id].trigger == Trigger.LOGIN
    assert not worker(service.history)
