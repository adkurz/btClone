"""Native English transfer endpoint selection and local picker availability."""

from dataclasses import replace
from uuid import uuid4

import pytest
import wx

from btclone.domain.models import Language
from btclone.domain.remotes import Remote
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.localization import Translation
from btclone.ui.transfer_endpoint import TransferInputError
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_text import profile_text


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_new_transfer_profiles_show_changed_upstream_defaults(
    language, rclone_defaults
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    defaults = replace(
        rclone_defaults, transfers=6, checkers=12, max_delete=7, checksum=True
    )
    dialog = TransferForm(
        parent, Translation(language), str(uuid4()), (), defaults=defaults
    )
    try:
        dialog.Show()
        app.Yield()
        dialog.fields["name"].ChangeValue("new upstream defaults")
        dialog.fields["source"].ChangeValue("C:\\source")
        dialog.fields["destination"].ChangeValue("C:\\destination")
        result = dialog.collect()
        for key in ("bandwidth", "transfers", "checkers", "max_delete", "checksum"):
            assert getattr(result, key) == getattr(defaults, key)
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
def test_renaming_local_to_sftp_profile_preserves_inherited_limits(rclone_defaults):
    config_id = str(uuid4())
    sftp = Remote(config_id, str(uuid4()), "0" * 64, "StorageBoxRH", "sftp")
    saved = TransferProfile.new(
        config_id,
        "StorageBoxBackup",
        Endpoint(r"D:\Backup"),
        Endpoint("Backup", sftp.remote_id),
    )
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    dialog = TransferForm(
        None,
        Translation(Language.ENGLISH),
        config_id,
        (sftp,),
        saved,
        defaults=rclone_defaults,
    )
    try:
        dialog.fields["name"].ChangeValue("ExtStorageBoxBackup")
        renamed = replace(saved, name="ExtStorageBoxBackup")
        assert dialog.collect() == renamed
        dialog.fields["transfers"].ChangeValue("3")
        assert dialog.collect().transfers == 3
    finally:
        dialog.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("transfers,checkers", [(4, 8), (6, 12)])
def test_native_transfer_rclone_defaults_and_saved_values(
    language, explicit, transfers, checkers, workspace, rclone_defaults
):
    from test_transfers import profile

    from btclone.infrastructure.transfer_store import TransferStore

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    defaults = replace(rclone_defaults, transfers=transfers, checkers=checkers)
    p = replace(profile(), kind=TransferKind.SYNC)
    if explicit:
        # Values saved by earlier versions remain explicit, including 0 and -1.
        p = replace(p, transfers=2, checkers=4, bandwidth=0, max_delete=-1)
    store = TransferStore(workspace)
    store.save(p)
    p = TransferStore(workspace).profiles()[0]
    translation = Translation(language)
    expected = (
        p
        if explicit
        else replace(
            p,
            bandwidth=defaults.bandwidth,
            transfers=defaults.transfers,
            checkers=defaults.checkers,
            max_delete=defaults.max_delete,
        )
    )
    dialog = TransferForm(parent, translation, p.config_id, (), p, defaults=defaults)
    try:
        dialog.Show()
        app.Yield()
        assert dialog.collect() == expected
        for key in ("bandwidth", "transfers", "checkers", "max_delete"):
            value = getattr(expected, key)
            assert dialog.fields[key].GetValue() == str(value)
            label = dialog.fields[key].GetPrevSibling().GetLabel()
            assert label
            dialog.fields[key].ChangeValue(" ")
            with pytest.raises(ValueError):
                dialog.collect()
            dialog.fields[key].ChangeValue(str(value))
        store.save(dialog.collect())
        assert TransferStore(workspace).profiles() == (expected,)
        details = profile_text(expected, translation.gettext)
        assert translation.gettext("rclone default") not in details
        assert "None" not in details
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
def test_transfer_operation_switch_preserves_but_ignores_inactive_deletion_draft(
    rclone_defaults,
):
    from test_transfers import profile

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    saved = replace(profile(), kind=TransferKind.SYNC, max_delete=5)
    dialog = TransferForm(
        None,
        Translation(Language.ENGLISH),
        saved.config_id,
        (),
        saved,
        defaults=rclone_defaults,
    )
    try:
        dialog.Show()
        app.Yield()
        field = dialog.fields["max_delete"]
        assert field.IsShownOnScreen()
        field.ChangeValue("invalid")
        for kind in (TransferKind.COPY, TransferKind.MOVE, TransferKind.BISYNC):
            dialog.kind.SetSelection(list(TransferKind).index(kind))
            dialog.update_kind()
            assert not field.IsShownOnScreen()
            assert dialog.collect().max_delete == saved.max_delete
        dialog.kind.SetSelection(list(TransferKind).index(TransferKind.SYNC))
        dialog.update_kind()
        assert field.IsShownOnScreen() and field.GetValue() == "invalid"
        with pytest.raises(TransferInputError) as error:
            dialog.collect()
        assert error.value.control == field
        field.ChangeValue("0")
        assert dialog.collect().max_delete == 0
    finally:
        dialog.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("saved_remote", [False, True])
def test_native_transfer_folder_picker_tracks_location(
    language, saved_remote, monkeypatch, rclone_defaults
):
    from test_transfers import profile

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    p = replace(profile(), bandwidth=0, transfers=4, checkers=8, max_delete=-1)
    remotes = tuple(
        Remote(p.config_id, str(uuid4()), "0" * 64, name, "local")
        for name in ("first", "second")
    )
    if saved_remote:
        p = replace(
            p,
            **{
                key: Endpoint(f"{key}/folder", remotes[0].remote_id)
                for key in ("source", "destination", "backup")
            },
        )
    dialog = TransferForm(
        parent,
        Translation(language),
        p.config_id,
        remotes,
        p if saved_remote else None,
        defaults=rclone_defaults,
    )

    def forbidden_picker(*args, **kwargs):
        pytest.fail("A remote endpoint must never open the local directory picker")

    monkeypatch.setattr(wx, "DirDialog", forbidden_picker)
    try:
        dialog.Show()
        app.Yield()
        if saved_remote:
            assert dialog.collect() == p
        assert not dialog.fields["includes"].IsShownOnScreen()
        dialog.fields["destination"].SetFocus()
        dialog.fields["destination"].Navigate(wx.NavigationKeyEvent.IsForward)
        app.Yield()
        expected = (
            dialog.advanced if saved_remote else dialog.endpoints["destination"].button
        )
        assert wx.Window.FindFocus() == expected
        dialog.advanced.SetValue(True)
        event = wx.CommandEvent(wx.wxEVT_CHECKBOX, dialog.advanced.GetId())
        event.SetEventObject(dialog.advanced)
        dialog.advanced.GetEventHandler().ProcessEvent(event)
        assert dialog.fields["includes"].IsShownOnScreen()
        for key, following in (
            ("source", dialog.endpoints["destination"].location),
            ("destination", dialog.advanced),
            ("backup", dialog.fields["includes"]),
        ):
            button = dialog.endpoints[key].button
            location = dialog.endpoints[key].location
            field = dialog.fields[key]
            assert button.IsShown() is not saved_remote
            field.ChangeValue(f"{key}/retained")
            for index in (1, 2, 0):
                location.SetSelection(index)
                event = wx.CommandEvent(wx.wxEVT_CHOICE, location.GetId())
                event.SetEventObject(location)
                location.SetFocus()
                location.GetEventHandler().ProcessEvent(event)
                app.Yield()
                assert button.IsShown() == (index == 0)
                assert wx.Window.FindFocus() == location
                assert field.GetValue() == f"{key}/retained"
                if index:
                    dialog.endpoints[key].browse()
                    assert location.GetSelection() == index
                field.SetFocus()
                field.Navigate(wx.NavigationKeyEvent.IsForward)
                app.Yield()
                assert wx.Window.FindFocus() == (button if index == 0 else following)
        dialog.fields["name"].ChangeValue("retained profile")
        for key in ("source", "destination", "backup"):
            dialog.endpoints[key].location.SetSelection(2)
        collected = dialog.collect()
        for key in ("source", "destination", "backup"):
            assert getattr(collected, key) == Endpoint(
                f"{key}/retained", remotes[1].remote_id
            )
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("accept", [False, True])
def test_native_transfer_local_picker_result_and_focus(
    language, accept, monkeypatch, rclone_defaults
):
    from test_transfers import profile

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    p = profile()
    dialog = TransferForm(
        parent, Translation(language), p.config_id, (), p, defaults=rclone_defaults
    )
    destroyed = []

    class Picker:
        def __init__(self, parent, caption):
            assert parent == dialog
            assert caption

        def ShowModal(self):
            return wx.ID_OK if accept else wx.ID_CANCEL

        def GetPath(self):
            return "C:\\chosen"

        def Destroy(self):
            destroyed.append(True)

    monkeypatch.setattr(wx, "DirDialog", Picker)
    try:
        dialog.Show()
        app.Yield()
        dialog.advanced.SetValue(True)
        dialog.update_advanced()
        for key in ("source", "destination", "backup"):
            original = dialog.fields[key].GetValue()
            button = dialog.endpoints[key].button
            assert button.IsShown()
            event = wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId())
            event.SetEventObject(button)
            button.GetEventHandler().ProcessEvent(event)
            app.Yield()
            assert dialog.fields[key].GetValue() == (
                "C:\\chosen" if accept else original
            )
            assert dialog.endpoints[key].location.GetSelection() == 0
            assert wx.Window.FindFocus() == dialog.fields[key]
        assert len(destroyed) == 3
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_remote_input_errors_use_selectable_dialog_and_restore_field(
    language, monkeypatch, rclone_defaults
):
    from uuid import uuid4

    from btclone.domain.remotes import Remote

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    config_id = str(uuid4())
    remotes = tuple(
        Remote(config_id, str(uuid4()), "0" * 64, name, "alias")
        for name in ("Dropbox", "Rattenschlüssel")
    )
    dialog = TransferForm(
        parent, Translation(language), config_id, remotes, defaults=rclone_defaults
    )
    original_modal = wx.Dialog.ShowModal
    errors = []

    def dismiss(error):
        assert error.GetParent() == dialog and error.GetTitle() == dialog._("Error")
        fields = [c for c in error.GetChildren() if isinstance(c, wx.TextCtrl)]
        assert len(fields) == 2 and all(c.GetValue() for c in fields)
        assert all(c.GetWindowStyle() & wx.TE_READONLY for c in fields)
        errors.append(fields[0].GetValue())
        wx.CallAfter(lambda: error.EndModal(wx.ID_OK))
        return original_modal(error)

    monkeypatch.setattr(wx.Dialog, "ShowModal", dismiss)
    try:
        dialog.Show()
        app.Yield()
        dialog.fields["name"].ChangeValue("retained draft")
        dialog.endpoints["source"].location.SetSelection(1)
        dialog.endpoints["destination"].location.SetSelection(2)
        dialog.fields["destination"].ChangeValue("/")
        for invalid in ("/../secret", "//absolute", "a:b", "a\\b", "x\nsecret"):
            dialog.fields["source"].ChangeValue(invalid)
            dialog.save()
            app.Yield()
            assert wx.Window.FindFocus() == dialog.fields["source"]
            assert dialog.fields["source"].GetValue() == invalid
            assert dialog.result is None and not dialog.pending
            assert invalid not in errors[-1]
        dialog.fields["source"].ChangeValue("/test")
        dialog.fields["backup"].ChangeValue("/versions")
        dialog.endpoints["backup"].location.SetSelection(1)
        dialog.save()
        app.Yield()
        assert dialog.advanced.GetValue() and dialog.advanced_settings.IsShownOnScreen()
        assert wx.Window.FindFocus() == dialog.endpoints["backup"].location
        assert errors[-1] == dialog._(
            "The backup must use the same location as the destination."
        )
        dialog.fields["backup"].ChangeValue("")
        assert dialog.collect().backup is None
        assert len(errors) == 6 and not hasattr(dialog, "error")
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize(
    "key,saved_path",
    [
        ("source", "source"),
        ("destination", "destination"),
        ("backup", ""),
        ("source_backup", "versions"),
    ],
)
def test_transfer_editor_requires_explicit_replacement_for_unavailable_remote(
    monkeypatch, rclone_defaults, key, saved_path
):
    from uuid import uuid4

    from test_transfers import profile

    from btclone.domain.remotes import Remote
    from btclone.domain.transfers import Endpoint, TransferKind

    saved_endpoint = Endpoint(saved_path, str(uuid4()))
    saved = replace(profile(), kind=TransferKind.BISYNC, **{key: saved_endpoint})
    replacement = Remote(saved.config_id, str(uuid4()), "a" * 64, "disk", "local")
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    submitted = []
    dialog = TransferForm(
        None,
        Translation(Language.ENGLISH),
        saved.config_id,
        (replacement,),
        saved,
        defaults=rclone_defaults,
        submit=submitted.append,
    )
    errors = []
    monkeypatch.setattr(
        "btclone.ui.transfer_form.show_error", lambda *args: errors.append(args)
    )
    try:
        dialog.Show()
        app.Yield()
        choice = dialog.endpoints[key].location
        assert choice.GetSelection() == 2
        assert choice.GetStringSelection() == dialog._("(Remote unavailable)")
        assert dialog.fields[key].GetValue() == (saved_path or "/")
        assert not dialog.endpoints[key].button.IsShown()
        dialog.fields["name"].ChangeValue("renamed transfer")
        dialog.save()
        assert len(errors) == 1 and not submitted and not dialog.pending
        assert wx.Window.FindFocus() == choice

        if key in {"backup", "source_backup"}:
            dialog.fields[key].ChangeValue("")
            assert getattr(dialog.collect(), key) is None
            dialog.fields[key].ChangeValue(saved_path or "/")

        choice.SetSelection(1)
        assert getattr(dialog.collect(), key) == Endpoint(
            saved_path, replacement.remote_id
        )
        choice.SetSelection(0)
        local = "C:\\replacement"
        dialog.fields[key].ChangeValue(local)
        dialog.save()
        assert len(submitted) == 1
        assert getattr(submitted[0], key) == Endpoint(local)
        assert submitted[0].profile_id == saved.profile_id
        assert submitted[0].name == "renamed transfer"
    finally:
        dialog.Destroy()
        app.Yield()
        app.Destroy()
