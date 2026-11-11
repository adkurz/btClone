"""Native settings-page focus for checkbox-only providers, including real Dropbox metadata."""

from collections.abc import Iterator
from dataclasses import replace
from pprint import pformat
from types import SimpleNamespace

import pytest
import win32con
import win32gui
import wx
from native_focus_helpers import focus_state
from native_keyboard_helpers import after_native_messages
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


def inspect_settings(
    app, remote_editor, *, checkbox_only, suggestions_first=False, visits=1
):
    parent = wx.Frame(None)
    translation = Translation(Language.ENGLISH).gettext
    form = RemoteForm(parent, remote_editor, translation)
    # Construct the actual browser preference without starting any provider work.
    setup = RemoteSetup(form, SimpleNamespace(service=None, owner=None, _=translation))
    failures = []
    closed = False
    pending: wx.CallLater | None = None

    def steps() -> Iterator[None]:
        editing = remote_editor.remote is not None
        if not editing:
            form.name.ChangeValue("new-account")
            assert wx.Window.FindFocus() == form.name, pformat(focus_state(form.name))
        for _ in range(visits):
            if not editing:
                form.next.SetFocus()
                win32gui.SendMessage(form.next.GetHandle(), win32con.BM_CLICK, 0, 0)
                yield
            assert form.step == 1
            assert form.back.IsEnabled() != editing
            assert [page.IsShownOnScreen() for page in form.pages] == [
                False,
                True,
                False,
                False,
            ]
            assert form.advanced.IsShownOnScreen() and setup.browser.IsShownOnScreen()
            if checkbox_only:
                assert not any(
                    field.control.IsShownOnScreen() for field in form.inputs.values()
                )
                assert wx.Window.FindFocus() == form.advanced, pformat(
                    focus_state(form.advanced)
                )
                assert form.advanced.Navigate(wx.NavigationKeyEvent.IsForward)
                yield
                assert wx.Window.FindFocus() == setup.browser, pformat(
                    focus_state(setup.browser)
                )
                assert setup.browser.Navigate(wx.NavigationKeyEvent.IsBackward)
                yield
                assert wx.Window.FindFocus() == form.advanced, pformat(
                    focus_state(form.advanced)
                )
            else:
                field = form.inputs["url", ""]
                first = field.suggestions if suggestions_first else field.control
                assert first is not None
                assert wx.Window.FindFocus() == first, pformat(focus_state(first))
                if suggestions_first:
                    assert (
                        first.GetRect().GetBottom() < field.control.GetRect().GetTop()
                    )
                    assert first.Navigate(wx.NavigationKeyEvent.IsForward)
                    yield
                    assert wx.Window.FindFocus() == field.control, pformat(
                        focus_state(field.control)
                    )
                    assert field.control.Navigate(wx.NavigationKeyEvent.IsBackward)
                    yield
                    assert wx.Window.FindFocus() == first, pformat(focus_state(first))
            if not editing:
                # Model the native Back action, including its initial focus.
                form.back.SetFocus()
                win32gui.SendMessage(form.back.GetHandle(), win32con.BM_CLICK, 0, 0)
                yield
                assert form.step == 0
                assert wx.Window.FindFocus() == form.name, pformat(
                    focus_state(form.name)
                )
        assert form.parameters == {} and form.removed == ()
        assert not setup.started

    scenario = steps()

    def finish() -> None:
        nonlocal closed
        if not closed:
            closed = True
            wx.CallAfter(form.EndModal, wx.ID_CANCEL)

    def advance() -> None:
        nonlocal pending
        if closed:
            return
        try:
            next(scenario)
        except StopIteration:
            finish()
        except BaseException as error:
            failures.append(error)
            finish()
        else:
            # A native timer runs after pending Windows focus/activation input;
            # CallAfter alone can run before those native messages are removed.
            pending = after_native_messages(advance)

    def timed_out() -> None:
        if not closed:
            failures.append(AssertionError("Native settings navigation timed out"))
            finish()

    deadline = wx.CallLater(8000, timed_out)
    try:
        pending = after_native_messages(advance)
        assert form.ShowModal() == wx.ID_CANCEL
        if failures:
            raise failures[0]
    finally:
        closed = True
        deadline.Stop()
        if pending is not None:
            pending.Stop()
        scenario.close()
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
def test_settings_focus_uses_visible_page_control(app, fields, editing):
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
        visits=2 if fields == "none" and not editing else 1,
    )


@pytest.mark.native
@pytest.mark.integration
def test_real_dropbox_metadata_focuses_settings_checkbox(app, configs):
    service, _root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    providers = RemoteService(service).registry(service.verified_active())
    provider = next(item for item in providers if item.name == "dropbox")
    inspect_settings(app, RemoteEditor(None, provider, {}), checkbox_only=True)
