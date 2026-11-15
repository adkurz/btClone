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
from btclone.ui.provider_picker import ProviderPicker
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
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("result", [wx.ID_OK, wx.ID_CANCEL])
def test_connection_type_picker_selection_and_focus(app, monkeypatch, language, result):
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
    parent.translation = translation
    catalog = ProviderCatalog(
        "fixture-config",
        "a" * 64,
        (Provider("local", "Local Disk", ()), Provider("fixture", "Cloud Storage", ())),
    )
    opened = []
    monkeypatch.setattr(
        workflow, "form", lambda editor, **kwargs: opened.append(editor)
    )

    def choose(dialog):
        assert dialog.GetTitle()
        labels = [
            child.GetLabel()
            for child in dialog.GetChildren()
            if isinstance(child, wx.StaticText)
        ]
        assert any(labels)
        dialog.search.SetValue("Disk")
        assert dialog.selected == catalog.providers[0]
        dialog.search.SetValue("CLOUD STORAGE")
        assert dialog.selected == catalog.providers[1]
        dialog.search.SetValue("no such provider")
        assert dialog.selected is None and not dialog.ok.IsEnabled()
        dialog.search.SetValue("  FIXTURE  ")
        assert dialog.selected == catalog.providers[1] and dialog.ok.IsEnabled()
        return result

    monkeypatch.setattr(ProviderPicker, "ShowModal", choose)
    try:
        parent.Show()
        workflow.choose_provider(catalog)
        app.Yield()
        if result == wx.ID_OK:
            assert len(opened) == 1
            assert opened[0].provider == catalog.providers[1]
            assert opened[0].scope == (catalog.config_id, catalog.revision)
        else:
            assert opened == []
        assert wx.Window.FindFocus() == table
    finally:
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_change_type_preserves_name_and_discards_provider_inputs(app, monkeypatch):
    parent = wx.Frame(None)
    origin = wx.Button(parent, label="New remote")
    translation = Translation(Language.ENGLISH)
    parent.translation = translation
    workflow = RemoteWorkflows(
        SimpleNamespace(owner=None, service=None, view=parent, _=translation.gettext)
    )
    first = editor().provider
    second = Provider("sftp", "SFTP", (Option("pass", "Password", password=True),))
    catalog = ProviderCatalog("fixture-config", "a" * 64, (second, first))
    choices = iter((wx.ID_CANCEL, wx.ID_OK, wx.ID_OK))
    opened, ended, failures = [], [], []
    show = RemoteForm.ShowModal

    def choose(dialog):
        assert dialog.GetParent() == opened[0]
        assert dialog.selected == first
        result = next(choices)
        if result == wx.ID_CANCEL or len(chosen) == 2:
            dialog.search.ChangeValue("sftp")
            dialog.filter()
            assert dialog.selected == second
        chosen.append(result)
        return result

    chosen = []

    def inspect(form):
        opened.append(form)

        def interact():
            try:
                assert wx.Window.FindFocus() == form.name
                password = form.inputs["pass", ""]
                assert password.control.IsShownOnScreen()
                assert form.editor.scope == (catalog.config_id, catalog.revision)
                if form.editor.provider == first:
                    form.name.ChangeValue("my-storage")
                    password.control.ChangeValue("test-secret")
                    change_type = next(
                        child
                        for child in form.pages[0].GetChildren()
                        if isinstance(child, wx.Button)
                    )
                    change_type.SetFocus()
                    for _ in range(2):  # Cancel, then confirm the current type.
                        click(change_type)
                        assert form.IsModal()
                        assert wx.Window.FindFocus() == change_type
                        assert password.value() == "test-secret"
                    click(change_type)
                else:
                    assert form.editor.provider == second
                    assert form.name.GetValue() == "my-storage"
                    assert password.value() == ""
                    click(form.cancel)
            except BaseException as exc:
                failures.append(exc)
                if form.IsModal():
                    form.EndModal(wx.ID_CANCEL)

        wx.CallAfter(interact)
        deadline = wx.CallLater(5000, form.EndModal, wx.ID_CANCEL)
        try:
            return show(form)
        finally:
            deadline.Stop()
            ended.append(form)

    monkeypatch.setattr(ProviderPicker, "ShowModal", choose)
    monkeypatch.setattr(RemoteForm, "ShowModal", inspect)
    try:
        parent.Show()
        origin.SetFocus()
        workflow.create_form(catalog, first)
        app.Yield()
        if failures:
            raise failures[0]
        assert len(ended) == 2 and ended == opened
        assert len(chosen) == 3
        assert wx.Window.FindFocus() == origin
    finally:
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_assistant_navigation_review_and_validation(app, language, monkeypatch):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(), Translation(language).gettext)
    try:
        form.Show()
        app.Yield()
        assert form.GetTitle()
        assert form.step == 0 and not form.back.IsEnabled()
        assert form.pages[0].IsShown() and not form.pages[1].IsShown()
        click(form.next)
        assert form.step == 0 and form.error.IsShown()
        form.name.ChangeValue("my-storage")
        assert not form.advanced.GetValue()
        assert not form.inputs["port", ""].control.IsShownOnScreen()
        assert all(input_.control.IsEnabled() for input_ in form.inputs.values())
        click(form.next)
        assert form.step == 0 and form.error.IsShown()
        assert form.inputs["url", ""].caption in form.error.GetValue()
        form.inputs["url", ""].control.ChangeValue("https://example.invalid/private")
        form.inputs["pass", ""].control.ChangeValue("test-secret-do-not-display")
        click(form.next)
        assert form.step == 1 and not form.error.IsShown()
        assert form.next.GetLabel() == ("&Save remote")
        assert "test-secret" not in form.review.GetValue()
        assert "https://" not in form.review.GetValue()
        click(form.back)
        assert form.step == 0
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
        form.show_step(0)
        form.inputs["port", ""].control.ChangeValue("70000")
        click(form.next)
        assert form.step == 0 and form.error.IsShown()
        assert form.advanced.GetValue() and form.advanced_panel.IsShown()
        assert form.inputs["port", ""].caption in form.error.GetValue()
        form.inputs["port", ""].control.ChangeValue("8443")
        form.collect()
        assert form.parameters["port"] == "8443"
        form.inputs["pass", ""].control.ChangeValue("cancelled-secret")
        wx.CallAfter(click, form.cancel)
        assert form.ShowModal() == wx.ID_CANCEL
        form.inputs["pass", ""].clear()
        assert form.inputs["pass", ""].value() == ""
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("editing", [False, True])
def test_native_advanced_checkbox_visibility_and_retained_input(app, language, editing):
    parent = wx.Frame(None)
    form = RemoteForm(parent, editor(editing=editing), Translation(language).gettext)
    try:
        if not editing:
            form.name.ChangeValue("new-storage")
        form.Show()
        form.show_step(0)
        app.Yield()
        checkbox = form.advanced
        assert isinstance(checkbox, wx.CheckBox)
        assert checkbox.GetLabel()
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
        assert not form.back.IsEnabled()
        click(form.next)
        assert form.step == 1
        click(form.back)
        assert form.step == 0 and checkbox.GetValue()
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
        assert dialog.GetTitle() == field.caption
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
@pytest.mark.parametrize("default", [False, True])
def test_boolean_checkbox_uses_default_or_saved_value(app, editing, default):
    parent = wx.Frame(None)
    backend = Provider(
        "fixture",
        "Fixture",
        (Option("tls", "", kind="bool", default=str(default).lower(), required=True),),
    )
    existing = editor(editing=editing).remote
    initial = not default if editing else default
    form = RemoteForm(
        parent,
        RemoteEditor(
            existing,
            backend,
            {"tls": str(initial).lower()} if editing else {},
            frozenset({"tls"}) if editing else frozenset(),
        ),
        lambda text: text,
    )
    try:
        form.Show()
        form.show_step(0)
        field = form.inputs["tls", ""]
        checkbox = field.control
        assert isinstance(checkbox, wx.CheckBox)
        app.Yield()
        handle = checkbox.GetHandle()
        assert win32gui.GetClassName(handle) == "Button"
        assert (
            win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 0xF
            == win32con.BS_CHECKBOX
        )
        assert field.caption in win32gui.GetWindowText(handle)
        assert checkbox.GetValue() == initial
        assert win32gui.SendMessage(handle, win32con.BM_GETCHECK, 0, 0) == (
            win32con.BST_CHECKED if initial else win32con.BST_UNCHECKED
        )
        if not editing:
            assert wx.Window.FindFocus() == form.name
            assert form.name.Navigate(wx.NavigationKeyEvent.IsForward)
            app.Yield()
        assert wx.Window.FindFocus() == checkbox
        form.collect()
        assert not form.parameters and not form.removed
        win32gui.SendMessage(handle, win32con.BM_CLICK, 0, 0)
        app.Yield()
        assert checkbox.GetValue() != initial
        assert wx.Window.FindFocus() == checkbox
        form.collect()
        assert form.parameters == {"tls": "false" if initial else "true"}
        assert not form.removed
        win32gui.SendMessage(handle, win32con.BM_CLICK, 0, 0)
        form.collect()
        assert not form.parameters and not form.removed
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize(
    ("stored", "checked", "unavailable"),
    [
        ("f", False, False),
        ("TRUE", True, False),
        ("", True, True),
        ("possibly-private", True, True),
        (None, True, True),
    ],
)
def test_boolean_checkbox_preserves_unchanged_saved_values(
    app, stored, checked, unavailable
):
    parent = wx.Frame(None)
    key = "prompt_for_password"
    backend = Provider(
        "fixture", "Fixture", (Option(key, "", kind="bool", default="true"),)
    )
    form = RemoteForm(
        parent,
        RemoteEditor(
            editor(editing=True).remote,
            backend,
            {key: stored} if stored is not None else {},
            frozenset({key}),
        ),
        lambda text: text,
    )
    try:
        field = form.inputs[key, ""]
        assert isinstance(field.control, wx.CheckBox)
        assert field.control.GetValue() == checked
        assert field.notice.IsShown() == unavailable
        form.collect()
        assert not form.parameters and not form.removed
        field.control.SetValue(not checked)
        form.collect()
        assert form.parameters == {key: "false" if checked else "true"}
        field.set_removed(True)
        form.collect()
        assert form.removed == (key,) and not form.parameters
        assert not field.control.IsEnabled()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()
