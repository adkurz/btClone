"""Native EN/DE transfer endpoint selection and local picker availability."""

from dataclasses import replace

import pytest
import wx

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.transfer_form import TransferForm


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("saved_remote", [False, True])
def test_native_transfer_folder_picker_tracks_location(
    language, saved_remote, monkeypatch
):
    from uuid import uuid4

    from test_transfers import profile

    from btclone.domain.remotes import Remote
    from btclone.domain.transfers import Endpoint

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    p = profile()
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
        parent, Translation(language), p.config_id, remotes, p if saved_remote else None
    )

    def forbidden_picker(*args, **kwargs):
        pytest.fail("A remote endpoint must never open the local directory picker")

    monkeypatch.setattr(wx, "DirDialog", forbidden_picker)
    try:
        dialog.Show()
        app.Yield()
        if saved_remote:
            assert dialog.collect() == p
        for key, following in (
            ("source", dialog.locations["destination"]),
            ("destination", dialog.locations["backup"]),
            ("backup", dialog.fields["includes"]),
        ):
            button = dialog.browse_buttons[key]
            location = dialog.locations[key]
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
                    dialog.browse(key)
                    assert location.GetSelection() == index
                field.SetFocus()
                field.Navigate(wx.NavigationKeyEvent.IsForward)
                app.Yield()
                assert wx.Window.FindFocus() == (button if index == 0 else following)
        dialog.fields["name"].ChangeValue("retained profile")
        for key in ("source", "destination", "backup"):
            dialog.locations[key].SetSelection(2)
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
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("accept", [False, True])
def test_native_transfer_local_picker_result_and_focus(language, accept, monkeypatch):
    from test_transfers import profile

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    parent.Show()
    p = profile()
    dialog = TransferForm(parent, Translation(language), p.config_id, (), p)
    destroyed = []

    class Picker:
        def __init__(self, parent, caption):
            assert parent == dialog
            assert caption == Translation(language).gettext("Choose a local directory")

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
        for key in ("source", "destination", "backup"):
            original = dialog.fields[key].GetValue()
            button = dialog.browse_buttons[key]
            assert button.IsShown()
            event = wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId())
            event.SetEventObject(button)
            button.GetEventHandler().ProcessEvent(event)
            app.Yield()
            assert dialog.fields[key].GetValue() == (
                "C:\\chosen" if accept else original
            )
            assert dialog.locations[key].GetSelection() == 0
            assert wx.Window.FindFocus() == dialog.fields[key]
        assert len(destroyed) == 3
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
        app.Destroy()
