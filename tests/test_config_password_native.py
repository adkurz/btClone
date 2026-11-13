"""Real modal password validation stays editable after invalid submissions."""

import pytest
import win32con
import win32gui
import wx
from native_focus_helpers import focus_state
from native_keyboard_helpers import after_native_messages, keyboard_modifiers, post_key
from test_native import app as app

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.config_dialog import password_dialog


def run_password_dialog(
    app, monkeypatch, language, scenario, *, new=True, preview=None
):
    """Drive real native controls; bound failures instead of reopening forever."""
    parent = wx.Frame(None)
    parent.Show()
    app.Yield()
    parent.Raise()
    app.Yield()
    original = wx.Dialog.ShowModal
    failures, errors, cleared = [], [], []
    calls = 0
    _ = Translation(language).gettext

    def message_box(message, caption, style, *, parent):
        errors.append((message, caption, parent.IsModal(), parent.IsShown()))
        return wx.OK

    def show(dialog):
        nonlocal calls
        is_preview = dialog.GetTitle() == _("Generated configuration password")
        if is_preview:
            assert preview is not None, "Only generation may reveal a password"
        else:
            calls += 1
            assert calls == 1, (
                "Invalid input must not close and reopen the modal dialog"
            )
        fields = [c for c in dialog.GetChildren() if isinstance(c, wx.TextCtrl)]
        steps = (preview if is_preview else scenario)(dialog, fields, errors, _)
        pending = None
        deadline = None

        original_destroy = dialog.Destroy

        def destroy():
            cleared.append((is_preview, [field.GetValue() for field in fields]))
            return original_destroy()

        monkeypatch.setattr(dialog, "Destroy", destroy)

        def advance():
            nonlocal pending
            try:
                next(steps)
            except StopIteration:
                # Native button/key delivery may still be pending. Only the
                # scenario's action may finish the dialog; the deadline below
                # must report a missing close instead of fabricating Cancel.
                return
            except BaseException as error:
                failures.append(error)
                dialog.EndModal(wx.ID_CANCEL)
            else:
                pending = after_native_messages(advance)

        def timed_out():
            failures.append(AssertionError("Password dialog scenario timed out"))
            if dialog.IsModal():
                dialog.EndModal(wx.ID_CANCEL)

        pending = after_native_messages(advance)
        deadline = wx.CallLater(8000, timed_out)
        try:
            return original(dialog)
        finally:
            pending.Stop()
            deadline.Stop()
            steps.close()

    monkeypatch.setattr(wx.Dialog, "ShowModal", show)
    monkeypatch.setattr(wx, "MessageBox", message_box)
    try:
        result = password_dialog(parent, _, new=new)
        if failures:
            raise failures[0]
        assert cleared[-1] == (False, ["", ""] if new else [""])
        assert all(not value for _, values in cleared for value in values)
        return result, errors
    finally:
        parent.Destroy()
        app.Yield()


def click(dialog, identifier):
    button = dialog.FindWindow(identifier)
    button.SetFocus()
    win32gui.SendMessage(button.GetHandle(), win32con.BM_CLICK, 0, 0)


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("invalid", ["mismatch", "empty"])
@pytest.mark.parametrize("cancel", [False, True])
def test_invalid_new_password_can_be_corrected_or_cancelled(
    app, monkeypatch, language, invalid, cancel
):
    def scenario(dialog, fields, errors, _):
        password, repeated = fields
        children = list(dialog.GetChildren())
        for field in fields:
            assert field.GetWindowStyle() & wx.TE_PASSWORD
            label = children[children.index(field) - 1]
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        assert wx.Window.FindFocus() == password, repr(focus_state(password))
        password.ChangeValue("fixture-secret" if invalid == "mismatch" else "")
        repeated.ChangeValue("different-secret" if invalid == "mismatch" else "")
        # Two separate attempts must each report once and leave an editable form.
        for count in (1, 2):
            click(dialog, wx.ID_OK)
            yield
            assert (
                errors
                == [
                    (
                        _("Enter a nonempty password and matching confirmation."),
                        _("Password required"),
                        True,
                        True,
                    )
                ]
                * count
            )
            assert dialog.IsModal() and dialog.IsShown()
            assert wx.Window.FindFocus() == (
                repeated if invalid == "mismatch" else password
            )
            assert password.GetValue() == (
                "fixture-secret" if invalid == "mismatch" else ""
            )
        if cancel:
            click(dialog, wx.ID_CANCEL)
        else:
            password.ChangeValue("fixture-secret")
            repeated.ChangeValue("fixture-secret")
            click(dialog, wx.ID_OK)
        yield

    result, errors = run_password_dialog(app, monkeypatch, language, scenario)
    assert result == (None if cancel else "fixture-secret")
    assert len(errors) == 2


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_existing_password_empty_validation_allows_correction(
    app, monkeypatch, language
):
    def scenario(dialog, fields, errors, _):
        (password,) = fields
        click(dialog, wx.ID_OK)
        yield
        assert len(errors) == 1 and errors[0][2:3] == (True,)
        assert wx.Window.FindFocus() == password
        password.ChangeValue("existing-fixture-secret")
        click(dialog, wx.ID_OK)
        yield

    result, errors = run_password_dialog(
        app, monkeypatch, language, scenario, new=False
    )
    assert result == "existing-fixture-secret" and len(errors) == 1


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("cancel", [False, True])
def test_generated_password_is_shown_once_then_masked(
    app, monkeypatch, language, cancel
):
    generated = []

    def preview(dialog, fields, errors, _):
        (field,) = fields
        assert dialog.IsModal() and dialog.IsShown()
        assert field.GetWindowStyle() & wx.TE_READONLY
        assert not field.GetWindowStyle() & wx.TE_PASSWORD
        children = list(dialog.GetChildren())
        label = children[children.index(field) - 1]
        assert isinstance(label, wx.StaticText)
        assert label.GetLabel() == _("&Generated password")
        assert wx.Window.FindFocus() == field, repr(focus_state(field))
        assert len(field.GetValue()) >= 32
        assert field.GetSelection() == (0, field.GetLastPosition())
        generated.append(field.GetValue())
        if cancel:
            post_key(field, win32con.VK_ESCAPE)
        else:
            click(dialog, wx.ID_OK)
        yield

    def scenario(dialog, fields, errors, _):
        generate = next(
            c
            for c in dialog.GetChildren()
            if isinstance(c, wx.Button)
            and c.GetLabel() == _("Generate and show a strong &password")
        )
        for count in (1, 2):
            click(dialog, generate.GetId())
            yield
            assert len(generated) == count
            assert fields[0].GetValue() == fields[1].GetValue() == generated[-1]
            assert all(field.GetWindowStyle() & wx.TE_PASSWORD for field in fields)
            assert wx.Window.FindFocus() == fields[0]
        assert generated[0] != generated[1]
        fields[1].ChangeValue("different-secret")
        click(dialog, wx.ID_OK)
        yield
        assert len(errors) == 1 and len(generated) == 2
        fields[1].ChangeValue(fields[0].GetValue())
        click(dialog, wx.ID_CANCEL if cancel else wx.ID_OK)
        yield

    with keyboard_modifiers():
        result, errors = run_password_dialog(
            app, monkeypatch, language, scenario, preview=preview
        )
    assert result == (None if cancel else generated[-1]) and len(errors) == 1


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("cancel", [False, True])
def test_keyboard_validation_then_enter_or_escape(app, monkeypatch, language, cancel):
    def scenario(dialog, fields, errors, _):
        password, repeated = fields
        password.ChangeValue("keyboard-fixture-secret")
        repeated.ChangeValue("different-secret")
        repeated.SetFocus()
        post_key(repeated, win32con.VK_RETURN)
        yield
        assert len(errors) == 1 and errors[0][2]
        assert wx.Window.FindFocus() == repeated
        if cancel:
            post_key(repeated, win32con.VK_ESCAPE)
        else:
            # The invalid confirmation is selected so typing replaces it.
            repeated.WriteText(password.GetValue())
            assert repeated.GetValue() == password.GetValue()
            post_key(repeated, win32con.VK_RETURN)
        yield

    with keyboard_modifiers():
        result, errors = run_password_dialog(app, monkeypatch, language, scenario)
    assert result == (None if cancel else "keyboard-fixture-secret")
    assert len(errors) == 1
