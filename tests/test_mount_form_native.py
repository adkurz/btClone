"""Source-independent native mount form checks in English."""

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
        assert form.mode.GetSelection() == 0 and not form.mode.IsEnabled()
        form.target_type.SetSelection(1)
        form.target_changed()
        assert form.mode.IsEnabled()
        form.preset.SetSelection(2)
        form.choose_preset(wx.CommandEvent())
        assert form.read_only.GetValue()
        assert form.cache_mode.GetSelection() == list(CacheMode).index(CacheMode.OFF)
        form.preset.SetSelection(1)
        form.choose_preset(wx.CommandEvent())
        form.fields["name"].ChangeValue("native fixture")
        form.fields["subpath"].ChangeValue(str(workspace / "content"))
        form.fields["target"].ChangeValue(str(workspace / "mounted"))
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
        assert form.result.vfs.cache_mode is PRESETS["general"].cache_mode
        assert form.result.automount and form.result.automatic_recovery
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
        assert wx.Window.FindFocus() == form.FindWindowById(wx.ID_OK)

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
