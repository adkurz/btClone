"""Native settings-page focus for checkbox-only providers, including real Dropbox metadata."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
import win32con
import win32gui
import wx
from test_remote_assistant import click, editor
from test_remote_name_native import app as app

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.remotes import Option, Provider, Remote, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup


def inspect_settings(app, remote_editor, language, *, checkbox_only):
    parent = wx.Frame(None)
    translation = Translation(language).gettext
    form = RemoteForm(parent, remote_editor, translation)
    # Construct the actual browser preference without starting any provider work.
    setup = RemoteSetup(form, SimpleNamespace(service=None, owner=None, _=translation))
    failures = []

    def inspect():
        try:
            if remote_editor.remote is None:
                form.name.ChangeValue("new-account")
            assert wx.Window.FindFocus() == form.name
            for _ in range(2):
                form.next.SetFocus()
                win32gui.SendMessage(form.next.GetHandle(), win32con.BM_CLICK, 0, 0)
                app.Yield()
                assert form.step == 1
                assert form.heading.GetLabel() == translation(
                    "Step %(number)s of 3: %(title)s"
                ) % {"number": 2, "title": translation("Remote settings")}
                assert [page.IsShownOnScreen() for page in form.pages] == [
                    False,
                    True,
                    False,
                    False,
                ]
                assert (
                    form.advanced.IsShownOnScreen() and setup.browser.IsShownOnScreen()
                )
                if checkbox_only:
                    assert not any(
                        field.control.IsShownOnScreen()
                        for field in form.inputs.values()
                    )
                    assert wx.Window.FindFocus() == form.advanced
                    assert form.advanced.Navigate(wx.NavigationKeyEvent.IsForward)
                    assert wx.Window.FindFocus() == setup.browser
                    assert setup.browser.Navigate(wx.NavigationKeyEvent.IsBackward)
                    assert wx.Window.FindFocus() == form.advanced
                else:
                    assert wx.Window.FindFocus() == form.inputs["url", ""].control
                click(form.back)
                app.Yield()
                assert form.step == 0 and wx.Window.FindFocus() == form.name
            assert form.parameters == {} and form.removed == ()
            assert not setup.started
        except BaseException as error:
            failures.append(error)
        finally:
            form.EndModal(wx.ID_CANCEL)

    try:
        wx.CallAfter(inspect)
        assert form.ShowModal() == wx.ID_CANCEL
        if failures:
            raise failures[0]
    finally:
        setup.dispose()
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("editing", [False, True])
@pytest.mark.parametrize("fields", ["none", "hidden", "advanced", "basic"])
def test_settings_focus_uses_visible_page_control(app, language, editing, fields):
    remote_editor = editor(editing=editing)
    if fields != "basic":
        provider = Provider(
            "fixture",
            "Fixture",
            ()
            if fields == "none"
            else (
                Option(
                    "optional", "Optional", hidden=fields == "hidden", advanced=True
                ),
            ),
        )
        remote_editor = RemoteEditor(remote_editor.remote, provider, {})
    inspect_settings(app, remote_editor, language, checkbox_only=fields != "basic")


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("editing", [False, True])
def test_real_dropbox_metadata_focuses_settings_checkbox(
    app, configs, language, editing
):
    service, _root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    providers = RemoteService(service).registry(service.verified_active())
    provider = next(item for item in providers if item.name == "dropbox")
    remote = (
        Remote(str(uuid4()), str(uuid4()), "a" * 64, "saved-account", "dropbox")
        if editing
        else None
    )
    inspect_settings(
        app, RemoteEditor(remote, provider, {}), language, checkbox_only=True
    )
