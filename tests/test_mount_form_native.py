"""Source-independent native mount form checks in English."""

from pprint import pformat
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from test_native import app as app

from btclone.domain.models import Language
from btclone.domain.mounts import PRESETS, CacheMode, MountMode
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
        body = form.fields["name"].GetParent()
        children = list(body.GetChildren())
        for control in (
            *form.fields.values(),
            form.remote,
            form.target_type,
            form.mode,
            form.preset,
            form.cache_mode,
        ):
            label = children[children.index(control) - 1]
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
        assert wx.Window.FindFocus() == form.fields["name"], pformat(
            focus_state(form.fields["name"])
        )
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        assert form.result.mode == MountMode.FIXED
        assert form.result.config_id == remote.config_id
        assert form.result.remote_id == remote.remote_id
        assert form.result.name == "native fixture"
        assert form.result.vfs.cache_mode is PRESETS["general"].cache_mode
    finally:
        form.Destroy()
        app.Yield()
