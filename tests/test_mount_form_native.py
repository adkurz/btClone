"""Source-independent native mount form checks in English."""

from pathlib import Path
from pprint import pformat
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from test_native import app as app

from btclone.domain.models import Language
from btclone.domain.mounts import PRESETS, CacheMode, MountMode, MountProfile
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.ui.mount_form import MountForm


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_mount_form_labels_target_modes_presets_and_modal_save(
    app, workspace, language
):
    """These controls depend on locale and remote identity, not source/protection."""
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    translation = Translation(language)
    form = MountForm(None, translation, (remote,), selected=remote)
    try:
        for control in (
            *form.fields.values(),
            form.remote,
            form.target_type,
            form.mode,
            form.preset,
            form.cache_mode,
        ):
            label = control.GetPrevSibling()
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        assert not form.automatic_recovery.GetValue()
        assert form.automatic_recovery.GetLabel() == translation.gettext(
            "Automatic reco&very"
        )
        form.target_type.SetSelection(2)
        form.target_changed()
        assert form.fields["parent_folder"].GetValue() == ""
        assert form.mode.GetSelection() == 0 and not form.mode.IsEnabled()
        form.target_type.SetSelection(1)
        form.target_changed()
        assert form.mode.IsEnabled()
        assert form.cache_mode.GetSelection() == list(CacheMode).index(CacheMode.FULL)
        assert not form.read_only.GetValue()
        assert form.preset.GetSelection() == 0
        assert form.preset.GetString(0) == translation.gettext("General purpose")
        form.preset.SetSelection(2)
        form.choose_preset(wx.CommandEvent())
        assert form.read_only.GetValue()
        assert form.cache_mode.GetSelection() == list(CacheMode).index(CacheMode.OFF)
        form.preset.SetSelection(0)
        form.choose_preset(wx.CommandEvent())
        form.fields["name"].ChangeValue("native fixture")
        form.fields["subpath"].ChangeValue(str(workspace / "content"))
        form.fields["parent_folder"].ChangeValue(str(workspace))
        form.fields["folder_name"].SetValue("mounted")
        form.target_type.SetSelection(2)
        form.target_changed()

        # Retain the actual modal lifecycle and first meaningful control focus.
        form.Show()
        app.Yield()
        assert form.preset.IsShownOnScreen()
        assert not form.cache_mode.IsShownOnScreen()
        assert form.automount.IsShownOnScreen()
        assert form.automatic_recovery.IsShownOnScreen()
        assert wx.Window.FindFocus() == form.fields["name"], pformat(
            focus_state(form.fields["name"])
        )
        current = form.target_type
        current.SetFocus()
        for control in (
            form.fields["parent_folder"],
            form.browse_button,
            form.fields["folder_name"],
        ):
            current.Navigate(wx.NavigationKeyEvent.IsForward)
            assert wx.Window.FindFocus() == control, pformat(focus_state(control))
            current = control
        form.preset.SetFocus()
        current = form.preset
        for control in (form.automount, form.automatic_recovery, form.advanced):
            current.Navigate(wx.NavigationKeyEvent.IsForward)
            assert wx.Window.FindFocus() == control, pformat(focus_state(control))
            current = control

        form.automount.SetValue(True)
        form.automatic_recovery.SetValue(True)
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        assert form.result.mode == MountMode.FIXED
        assert form.result.config_id == remote.config_id
        assert form.result.remote_id == remote.remote_id
        assert form.result.name == "native fixture"
        assert form.result.target == str(workspace / "mounted")
        assert form.result.vfs == PRESETS["general"]
        assert form.result.automount and form.result.automatic_recovery
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("folder_blocked", [False, True, None])
def test_folder_policy_notice_follows_the_target_choice(app, folder_blocked):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    form = MountForm(
        None,
        Translation(Language.ENGLISH),
        (remote,),
        selected=remote,
        folder_blocked=folder_blocked,
    )
    try:
        form.Show()
        app.Yield()
        choice = form.target_type
        choice.SetFocus()
        notice = form.folder_policy_notice
        assert choice.GetSelection() == 0
        assert notice is None or not notice.IsShownOnScreen()

        def select(kind):
            choice.SetSelection(kind)
            choice.ProcessEvent(wx.CommandEvent(wx.EVT_CHOICE.typeId, choice.GetId()))
            assert choice.GetSelection() == kind
            assert wx.Window.FindFocus() == choice, pformat(focus_state(choice))

        select(2)
        if folder_blocked is False:
            assert notice is None
        else:
            assert notice.IsShownOnScreen()
            label, message = notice.GetChildren()
            assert isinstance(label, wx.StaticText) and label.GetLabel()
            assert isinstance(message, wx.TextCtrl) and not message.IsEditable()
            assert message.GetName() == label.GetLabel()
            assert message.GetValue()
            choice.Navigate(wx.NavigationKeyEvent.IsForward)
            assert wx.Window.FindFocus() == message, pformat(focus_state(message))
            choice.SetFocus()

        for drive_target in (1, 0):
            select(drive_target)
            assert notice is None or not notice.IsShownOnScreen()
            assert form.mode.IsEnabled()
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.native
def test_folder_suggestion_tracks_profile_until_edited(app, workspace, monkeypatch):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    form = MountForm(
        None,
        Translation(Language.ENGLISH),
        (remote,),
        selected=remote,
        default_parent=str(workspace),
    )
    picked = []

    class ParentPicker:
        def __init__(self, owner, message, *, defaultPath, style):
            picked.append((defaultPath, style))

        def ShowModal(self):
            return wx.ID_OK

        def GetPath(self):
            return str(workspace)

        def Destroy(self):
            pass

    monkeypatch.setattr(wx, "DirDialog", ParentPicker)
    try:
        form.target_type.SetSelection(2)
        form.target_changed()
        form.Show()
        app.Yield()
        name = form.fields["name"]
        folder_name = form.fields["folder_name"]
        parent = form.fields["parent_folder"]
        assert parent.GetValue() == str(workspace)
        assert folder_name.GetValue() == remote.name
        name.SetValue("  München:/ " + "📁" * 8)
        assert folder_name.GetValue() == "München " + "📁" * 5
        name.SetValue("NUL.txt")
        assert folder_name.GetValue() == "_NUL.txt"

        folder_name.SetValue("My own folder")
        name.SetValue("Renamed profile")
        parent.ChangeValue(str(workspace.anchor))
        form.browse(wx.CommandEvent())
        assert picked == [
            (str(workspace.anchor), wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST)
        ]
        assert parent.GetValue() == str(workspace)
        assert folder_name.GetValue() == "My own folder"
        assert wx.Window.FindFocus() == folder_name
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.native
def test_existing_folder_target_is_preserved_and_invalid_edits_are_rejected(
    app, workspace, monkeypatch
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    parent = Path(workspace.anchor)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Saved profile",
        target=str(parent / ("Existing mount name " + "x" * 35)),
    )
    form = MountForm(
        None,
        Translation(Language.ENGLISH),
        (remote,),
        profile,
        default_parent=str(workspace),
    )
    errors = []
    monkeypatch.setattr(
        "btclone.ui.mount_form.show_error", lambda *args: errors.append(args)
    )
    try:
        form.Show()
        app.Yield()
        parent_control = form.fields["parent_folder"]
        folder_control = form.fields["folder_name"]
        saved_name = Path(profile.target).name
        assert parent_control.GetValue() == str(parent)
        assert folder_control.GetValue() == saved_name
        form.fields["name"].SetValue("Renamed profile")
        assert folder_control.GetValue() == saved_name

        parent_control.SetValue("relative")
        form.save(wx.CommandEvent())
        assert form.result is None and len(errors) == 1
        assert wx.Window.FindFocus() == parent_control
        parent_control.SetValue(str(parent))

        for count, invalid in enumerate(
            ("", "..", r"nested\folder", "D:escape", "CON", "trailing."), 2
        ):
            folder_control.SetValue(invalid)
            form.save(wx.CommandEvent())
            assert form.result is None and len(errors) == count
            assert wx.Window.FindFocus() == folder_control

        folder_control.SetValue(saved_name)
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        assert form.result.target == profile.target
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.native
def test_mount_advanced_settings_preserve_draft_and_reveal_invalid_field(
    app, monkeypatch
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    form = MountForm(None, Translation(Language.ENGLISH), (remote,), selected=remote)
    errors = []
    monkeypatch.setattr(
        "btclone.ui.mount_form.show_error", lambda *args: errors.append(args)
    )
    try:
        form.Show()
        app.Yield()
        form.advanced.SetFocus()
        form.advanced.Navigate(wx.NavigationKeyEvent.IsForward)
        assert wx.Window.FindFocus() == form.FindWindow(wx.ID_OK)

        form.preset.SetSelection(len(PRESETS))
        form.choose_preset(wx.CommandEvent())
        field = form.fields["buffer_mib"]
        assert form.advanced.GetValue() and field.IsShownOnScreen()
        form.advanced.SetFocus()
        form.advanced.Navigate(wx.NavigationKeyEvent.IsForward)
        assert wx.Window.FindFocus() == form.cache_mode
        field.SetValue("invalid")
        form.advanced.SetValue(False)
        form.update_advanced()
        assert not field.IsShownOnScreen()
        assert form.automount.IsShownOnScreen()
        assert form.automatic_recovery.IsShownOnScreen()

        form.save(wx.CommandEvent())
        assert form.result is None and len(errors) == 1
        assert field.IsShownOnScreen() and wx.Window.FindFocus() == field
        assert field.GetValue() == "invalid"
        field.SetValue("42")
        form.advanced.SetValue(False)
        form.update_advanced()
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        assert form.result.vfs.buffer_mib == 42
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("available", ["none", "same_config", "other_config"])
def test_mount_editor_requires_explicit_replacement_for_unavailable_remote(
    app, monkeypatch, available
):
    config_id, remote_id = str(uuid4()), str(uuid4())
    profile = MountProfile(str(uuid4()), config_id, remote_id, "saved", "", "auto")
    replacement = Remote(
        str(uuid4()) if available == "other_config" else config_id,
        remote_id if available == "other_config" else str(uuid4()),
        "a" * 64,
        "disk",
        "local",
    )
    remotes = () if available == "none" else (replacement,)
    form = MountForm(None, Translation(Language.ENGLISH), remotes, profile)
    errors = []
    monkeypatch.setattr(
        "btclone.ui.mount_form.show_error", lambda *args: errors.append(args)
    )

    outcomes = []
    monkeypatch.setattr(form, "EndModal", outcomes.append)
    try:
        form.Show()
        app.Yield()
        assert form.remote.GetSelection() == len(remotes)
        assert form.remote.GetStringSelection() == form._("(Remote unavailable)")
        form.fields["name"].ChangeValue("renamed profile")
        form.save(wx.CommandEvent())
        assert form.result is None and len(errors) == 1 and not outcomes
        assert wx.Window.FindFocus() == form.remote

        if remotes:
            form.remote.SetSelection(0)
            form.save(wx.CommandEvent())
            assert outcomes == [wx.ID_OK]
            assert form.result.profile_id == profile.profile_id
            assert form.result.config_id == replacement.config_id
            assert form.result.remote_id == replacement.remote_id
            assert form.result.name == "renamed profile"
    finally:
        form.Destroy()
        app.Yield()
