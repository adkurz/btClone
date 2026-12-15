"""Native settings-page controls, including real Dropbox metadata."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
import wx
from test_remote_assistant import editor
from test_remote_name_native import app as app

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.remotes import Option, Provider, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup


def inspect_settings(app, remote_editor, *, checkbox_only, suggestions_first=False):
    parent = wx.Frame(None)
    translation = Translation(Language.ENGLISH).gettext
    form = RemoteForm(parent, remote_editor, translation, initial_name="new-account")
    # Construct the actual browser preference without starting any provider work.
    setup = RemoteSetup(form, SimpleNamespace(service=None, owner=None, _=translation))
    try:
        form.Show()
        app.Yield()
        assert form.step == 0 and not form.back.IsEnabled()
        assert [page.IsShownOnScreen() for page in form.pages] == [True, False, False]
        assert form.advanced.IsShownOnScreen() and setup.browser.IsShownOnScreen()
        if checkbox_only:
            assert not any(
                field.control.IsShownOnScreen() for field in form.inputs.values()
            )
        else:
            field = form.inputs["url", ""]
            assert field.control.IsShownOnScreen()
            if suggestions_first:
                assert field.suggestions.IsShownOnScreen()
                assert (
                    field.suggestions.GetRect().GetBottom()
                    < field.control.GetRect().GetTop()
                )
        assert form.parameters == {} and form.removed == ()
        assert not setup.started
    finally:
        setup.dispose()
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize(
    ("fields", "editing"),
    [
        ("none", False),
        ("none", True),
        ("hidden", False),
        ("advanced", True),
        ("basic", True),
        ("suggestions", False),
        ("suggestions", True),
    ],
)
def test_settings_show_applicable_page_controls(app, fields, editing):
    remote_editor = editor(editing=editing)
    if fields == "suggestions":
        provider = remote_editor.provider
        option = replace(
            provider.option("url"), examples=(("https://example.test", ""),)
        )
        remote_editor = replace(
            remote_editor, provider=replace(provider, options=(option,))
        )
    elif fields != "basic":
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
    inspect_settings(
        app,
        remote_editor,
        checkbox_only=fields not in {"basic", "suggestions"},
        suggestions_first=fields == "suggestions",
    )


@pytest.mark.native
@pytest.mark.integration
def test_real_dropbox_metadata_reaches_settings_checkbox(app, configs):
    service, _root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    providers = RemoteService(service).registry(service.verified_active())
    provider = next(item for item in providers if item.name == "dropbox")
    inspect_settings(app, RemoteEditor(None, provider, {}), checkbox_only=True)
