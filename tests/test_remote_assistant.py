"""Native assistant regressions: navigation, implicit edits and secret preservation."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
import win32con
import win32gui
import wx

from btclone.domain.models import Language, OperationError
from btclone.domain.remotes import (
    Option,
    Provider,
    ProviderCatalog,
    Remote,
    RemoteEditor,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_workflows import RemoteWorkflows


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


def editor(*, editing=False):
    provider = Provider(
        "webdav",
        "WebDAV",
        (
            Option("url", "Server URL", required=True),
            Option("user", "Account"),
            Option("pass", "Password", password=True),
            Option("port", "Port", kind="int", default="443", advanced=True),
            Option(
                "no_check_certificate",
                "TLS bypass",
                kind="bool",
                default="false",
                advanced=True,
            ),
        ),
    )
    remote = (
        Remote(str(uuid4()), str(uuid4()), "a" * 64, "saved-connection", "webdav")
        if editing
        else None
    )
    return RemoteEditor(
        remote,
        provider,
        {"user": "existing-user", "port": "443"} if editing else {},
        frozenset({"url", "user", "pass", "port"}) if editing else frozenset(),
    )


def click(button):
    button.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
    )


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("result", [wx.ID_OK, wx.ID_CANCEL])
def test_connection_type_picker_wording_and_selection(
    app, monkeypatch, language, result
):
    parent = wx.Frame(None)
    table = wx.ListCtrl(parent)
    parent.table = table
    translation = Translation(language)
    workflow = RemoteWorkflows(
        SimpleNamespace(
            owner=None,
            service=None,
            view=parent,
            _=translation.gettext,
        )
    )
    # The real native dialog is constructed; only the user's modal choice is injected.
    catalog = ProviderCatalog("fixture-config", "a" * 64, (editor().provider,))
    opened = []
    monkeypatch.setattr(workflow, "form", opened.append)

    def choose(dialog):
        assert dialog.GetTitle() == (
            "Verbindungstyp wählen"
            if language == Language.GERMAN
            else "Choose remote type"
        )
        labels = [
            child.GetLabel()
            for child in dialog.GetChildren()
            if isinstance(child, wx.StaticText)
        ]
        assert (
            translation.gettext(
                "Choose the remote type. Provider descriptions supplied by rclone are in English."
            )
            in labels
        )
        dialog.SetSelection(0)
        return result

    monkeypatch.setattr(wx.SingleChoiceDialog, "ShowModal", choose)
    try:
        parent.Show()
        workflow.choose_provider(catalog)
        app.Yield()
        if result == wx.ID_OK:
            assert len(opened) == 1
            assert opened[0].provider.name == "webdav"
            assert opened[0].scope == (catalog.config_id, catalog.revision)
        else:
            assert opened == []
        assert wx.Window.FindFocus() == table
    finally:
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_assistant_navigation_review_and_validation(app, language, monkeypatch):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(), Translation(language).gettext)
    try:
        form.Show()
        app.Yield()
        assert form.GetTitle() == (
            "Verbindung hinzufügen" if language == Language.GERMAN else "Add remote"
        )
        assert form.step == 0 and not form.back.IsEnabled()
        assert form.pages[0].IsShown() and not form.pages[1].IsShown()
        click(form.next)
        assert form.step == 0 and form.error.IsShown()
        form.name.ChangeValue("my-storage")
        click(form.next)
        assert form.step == 1
        assert not form.advanced.GetValue()
        assert not form.inputs["port", ""].control.IsShownOnScreen()
        assert all(input_.control.IsEnabled() for input_ in form.inputs.values())
        click(form.next)
        assert form.step == 1 and "Server" in form.error.GetValue()
        form.inputs["url", ""].control.ChangeValue("https://example.invalid/private")
        form.inputs["pass", ""].control.ChangeValue("test-secret-do-not-display")
        click(form.next)
        assert form.step == 2 and not form.error.IsShown()
        assert form.next.GetLabel() == (
            "Verbindung &speichern" if language == Language.GERMAN else "&Save remote"
        )
        assert "test-secret" not in form.review.GetValue()
        assert "https://" not in form.review.GetValue()
        click(form.back)
        assert form.step == 1
        assert form.inputs["pass", ""].value() == "test-secret-do-not-display"
        form.inputs["pass", ""].control.ChangeValue("")
        click(form.next)
        assert "pass" not in form.parameters
        ended = []
        monkeypatch.setattr(form, "EndModal", ended.append)
        click(form.next)
        assert ended == [wx.ID_OK]
        assert form.parameters == {"url": "https://example.invalid/private"}
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_edit_keeps_redacted_values_and_only_submits_changes(app):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(editing=True), lambda text: text)
    try:
        form.collect()
        assert form.parameters == {} and form.removed == ()
        assert form.inputs["url", ""].value() == ""
        secret = form.inputs["pass", ""]
        assert secret.value() == "" and secret.control.GetWindowStyle() & wx.TE_PASSWORD
        secret.control.ChangeValue("replacement")
        form.collect()
        assert form.parameters == {"pass": "replacement"}
        secret.control.ChangeValue("")
        form.collect()
        assert form.parameters == {} and form.removed == ()
        user = form.inputs["user", ""]
        user.control.ChangeValue("new-user")
        form.collect()
        assert form.parameters == {"user": "new-user"}
        user.control.ChangeValue("existing-user")
        secret.set_removed(True)
        form.collect()
        assert form.parameters == {} and form.removed == ("pass",)
        user.control.ChangeValue("")
        form.collect()
        assert form.removed == ("user", "pass")
        form.inputs["url", ""].set_removed(True)
        with pytest.raises(OperationError):
            form.collect()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_advanced_invalid_value_and_cancel(app):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(), lambda text: text)
    try:
        form.name.ChangeValue("new-storage")
        form.inputs["url", ""].control.ChangeValue("https://example.invalid")
        form.show_step(1)
        form.inputs["port", ""].control.ChangeValue("70000")
        click(form.next)
        assert form.step == 1 and form.error.IsShown()
        assert form.advanced.GetValue() and form.advanced_panel.IsShown()
        assert "Port" in form.error.GetValue()
        form.inputs["port", ""].control.ChangeValue("8443")
        form.collect()
        assert form.parameters["port"] == "8443"
        form.inputs["pass", ""].control.ChangeValue("cancelled-secret")
        wx.CallAfter(click, form.FindWindowById(wx.ID_CANCEL))
        assert form.ShowModal() == wx.ID_CANCEL
        form.inputs["pass", ""].clear()
        assert form.inputs["pass", ""].value() == ""
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("editing", [False, True])
def test_native_advanced_checkbox_visibility_and_retained_input(app, language, editing):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(editing=editing), Translation(language).gettext)
    try:
        if not editing:
            form.name.ChangeValue("new-storage")
        form.Show()
        form.show_step(1)
        app.Yield()
        checkbox = form.advanced
        assert isinstance(checkbox, wx.CheckBox)
        assert checkbox.GetLabel() == (
            "Erweiterte Einstellungen anzeigen"
            if language == Language.GERMAN
            else "Schow advanced settings"
        )
        # Check the actual Windows control, rather than only the Python wrapper.
        assert win32gui.GetClassName(checkbox.GetHandle()) == "Button"
        assert (
            win32gui.GetWindowLong(checkbox.GetHandle(), win32con.GWL_STYLE) & 0xF
            == win32con.BS_CHECKBOX
        )
        assert not checkbox.GetValue() and not form.advanced_panel.IsShown()
        field = form.inputs["port", ""].control
        assert not field.IsShownOnScreen()
        for checked in (True, False, True):
            checkbox.SetFocus()
            win32gui.SendMessage(checkbox.GetHandle(), win32con.BM_CLICK, 0, 0)
            app.Yield()
            assert checkbox.GetValue() == checked
            assert win32gui.SendMessage(
                checkbox.GetHandle(), win32con.BM_GETCHECK, 0, 0
            ) == (win32con.BST_CHECKED if checked else win32con.BST_UNCHECKED)
            assert form.advanced_panel.IsShown() == checked
            assert field.IsShownOnScreen() == checked
            assert wx.Window.FindFocus() == checkbox
            if checked:
                field.ChangeValue("8443")
                form.ask_all.SetValue(True)
            assert field.GetValue() == "8443"
            assert form.ask_all.GetValue()
        click(form.back)
        click(form.next)
        assert form.step == 1 and checkbox.GetValue()
        assert field.GetValue() == "8443" and field.IsShownOnScreen()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_provider_questions_can_defer_required_input(app):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(), lambda text: text)
    try:
        form.ask_all.SetValue(True)
        form.collect()
        assert form.parameters == {
            "user": "",
            "port": "443",
            "no_check_certificate": "false",
        }
        assert "url" not in form.parameters and "pass" not in form.parameters
        form.ask_all.SetValue(False)
        with pytest.raises(OperationError):
            form.collect()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_field_details_removal_is_explicit_and_cancel_preserves_it(app, monkeypatch):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(editing=True), lambda text: text)
    field = form.inputs["pass", ""]
    response = [wx.ID_OK, True]

    def choose(dialog):
        assert dialog.GetTitle() == "Password"
        reset = next(c for c in dialog.GetChildren() if isinstance(c, wx.CheckBox))
        assert reset.IsShown()
        reset.SetValue(response[1])
        return response[0]

    monkeypatch.setattr(wx.Dialog, "ShowModal", choose)
    try:
        field.show_details(wx.CommandEvent())
        assert field.remove_saved and not field.control.IsEnabled()
        assert field.notice.GetLabel() == "Saved value will be removed."
        form.collect()
        assert form.removed == ("pass",) and not form.parameters
        response[:] = [wx.ID_CANCEL, False]
        field.show_details(wx.CommandEvent())
        assert field.remove_saved
        response[:] = [wx.ID_OK, False]
        field.show_details(wx.CommandEvent())
        assert not field.remove_saved and field.control.IsEnabled()
        assert field.value() == ""
        form.collect()
        assert not form.removed and not form.parameters
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("editing", [False, True])
def test_default_choice_keeps_protocol_values_out_of_display(app, editing):
    parent = wx.Frame(None)
    backend = Provider(
        "fixture",
        "Fixture",
        (Option("tls", "", kind="bool", default="false", required=True),),
    )
    existing = editor(editing=editing).remote
    form = RemoteForm(
        parent,
        RemoteEditor(
            existing,
            backend,
            {"tls": "true"} if editing else {},
            frozenset({"tls"}) if editing else frozenset(),
        ),
        lambda text: text,
    )
    try:
        field = form.inputs["tls", ""]
        assert field.control.GetStrings() == ["Use default", "No", "Yes"]
        field.control.SetSelection(0)
        form.collect()
        assert form.parameters == {}
        assert form.removed == (("tls",) if editing else ())
        field.control.SetSelection(1)
        form.collect()
        assert form.parameters == ({"tls": "false"} if editing else {})
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("stored", ["", "unknown-legacy-choice"])
def test_unchanged_legacy_choice_is_preserved(app, stored):
    parent = wx.Frame(None)
    backend = Provider("fixture", "Fixture", (Option("tls", "", kind="bool"),))
    form = RemoteForm(
        parent,
        RemoteEditor(
            editor(editing=True).remote,
            backend,
            {"tls": stored},
            frozenset({"tls"}),
        ),
        lambda text: text,
    )
    try:
        form.collect()
        assert not form.parameters and not form.removed
        form.inputs["tls", ""].set_removed(True)
        form.collect()
        assert form.removed == ("tls",)
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()
