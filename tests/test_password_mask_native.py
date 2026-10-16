"""Native protected password editing preserves unchanged values and normal edits."""

from uuid import uuid4

import pytest
import win32con
import win32gui
import wx

from btclone.domain.models import Language, OperationError
from btclone.domain.remotes import Option, Provider, Remote, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize(
    "present,saved",
    [
        (True, "fixture-secret"),
        (True, "x" * 65536),
        (True, "🔑-密码-e\u0301"),
        (True, "***"),
        (True, ""),
        (False, None),
        (True, None),
    ],
    ids=["saved", "long", "unicode", "asterisks", "empty", "absent", "unreadable"],
)
def test_password_is_in_its_native_field_with_normal_editing(
    app, language, present, saved
):
    _ = Translation(language).gettext
    parent = wx.Frame(None)
    field = Option("future_credential", "", password=True)
    model = RemoteEditor(
        Remote(str(uuid4()), str(uuid4()), "a" * 64, "saved-remote", "future_backend"),
        Provider("future_backend", "", (field,)),
        {},
        frozenset({field.name}) if present else frozenset(),
        passwords={field.name: saved} if present else {},
    )
    form = RemoteForm(parent, model, _)
    try:
        form.Show()
        form.show_step(1)
        app.Yield()
        input_ = form.inputs[field.name, ""]
        control = input_.control
        assert input_.value() == (saved or "")
        assert control.GetWindowStyle() & wx.TE_PASSWORD
        assert (
            win32gui.GetWindowLong(control.GetHandle(), win32con.GWL_STYLE)
            & win32con.ES_PASSWORD
        )
        assert win32gui.SendMessage(
            control.GetHandle(), win32con.EM_GETPASSWORDCHAR, 0, 0
        ) == ord("*")
        siblings = list(control.GetParent().GetChildren())
        assert isinstance(siblings[siblings.index(control) - 1], wx.StaticText)
        assert sum(isinstance(child, wx.TextCtrl) for child in siblings) == 1
        assert control.GetSize().width < form.GetSize().width
        assert control.GetSize().height < form.FromDIP(100)
        assert control.AcceptsFocusFromKeyboard()
        assert "Gespeichertes Passwort" not in [child.GetLabel() for child in siblings]
        form.collect()
        assert not form.parameters and not form.removed
        if saved:
            assert saved not in repr(model)
            control.SetSelection(0, len(saved[0].encode("utf-16-le")) // 2)
            win32gui.SendMessage(control.GetHandle(), win32con.WM_CHAR, ord("Z"), 0)
            form.collect()
            assert form.parameters == {field.name: "Z" + saved[1:]}
            control.ChangeValue(saved)
            form.collect()
            assert input_.value() == saved
            assert not form.parameters and not form.removed
            if len(saved) < 65536:
                control.SetInsertionPointEnd()
                win32gui.SendMessage(control.GetHandle(), win32con.WM_CHAR, ord("Z"), 0)
                form.collect()
                assert form.parameters == {field.name: saved + "Z"}
                control.Undo()
                form.collect()
                assert input_.value() == saved
                assert not form.parameters and not form.removed
        replacement = "*" * 9
        control.ChangeValue(replacement)
        form.collect()
        assert form.parameters == {field.name: replacement}
        form.show_step(2)
        form.show_step(1)
        assert input_.value() == replacement
        control.ChangeValue(saved or "")
        form.collect()
        assert not form.parameters and not form.removed
        control.ChangeValue("")
        form.collect()
        assert not form.parameters
        assert form.removed == ((field.name,) if saved else ())
        control.ChangeValue(saved or "")
        input_.set_removed(True)
        assert not control.IsEnabled()
        form.collect()
        assert form.removed == (field.name,)
        input_.set_removed(False)
        form.collect()
        assert not form.parameters and not form.removed
        control.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == control
    finally:
        form.dispose()
        assert not model.passwords
        assert input_.initial == ""
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_clearing_required_existing_password_requires_a_valid_value(app):
    parent = wx.Frame(None)
    field = Option("pass", "", password=True, required=True)
    form = RemoteForm(
        parent,
        RemoteEditor(
            Remote(
                str(uuid4()), str(uuid4()), "a" * 64, "saved-remote", "future_backend"
            ),
            Provider("future_backend", "", (field,)),
            {},
            frozenset({"pass"}),
            passwords={"pass": "fixture-secret"},
        ),
        lambda text: text,
    )
    try:
        form.inputs["pass", ""].control.ChangeValue("")
        with pytest.raises(OperationError):
            form.collect()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()


@pytest.mark.native
def test_oversized_native_unicode_paste_cannot_become_a_valid_truncated_password(app):
    parent = wx.Frame(None)
    form = RemoteForm(
        parent,
        RemoteEditor(
            None,
            Provider("future_backend", "", (Option("pass", "", password=True),)),
            {},
        ),
        lambda text: text,
    )
    try:
        control = form.inputs["pass", ""].control
        control.WriteText("🔑" * 65538)
        with pytest.raises(OperationError):
            form.collect()
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()
