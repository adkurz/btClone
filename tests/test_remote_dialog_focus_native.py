"""Global Add remote preserves the visible page and its native keyboard focus."""

from types import SimpleNamespace

import pytest
import win32con
import wx
from native_focus_helpers import focus_state
from native_keyboard_helpers import (
    after_native_messages,
    keyboard_modifiers,
    post_key,
)
from test_native import pump

from btclone.domain.models import Language
from btclone.domain.remotes import Provider, ProviderCatalog
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame
from btclone.ui.provider_picker import ProviderPicker
from btclone.ui.remote_controller import RemoteController
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_name_dialog import RemoteNameDialog

pytestmark = pytest.mark.native


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    ("origin", "cancel_at"),
    [
        ("remotes", "name"),
        ("add_button", "form"),
        ("mounts", "provider"),
        ("transfers", "provider"),
        ("transfers", "form"),
        ("history", "form"),
        ("overview", "form"),
        ("activity", "provider"),
    ],
)
def test_ctrl_n_escape_returns_to_visible_origin(
    app, monkeypatch, language, cancel_at, origin
):
    frame = MainFrame(Translation(language), language)
    catalog = ProviderCatalog("fixture-config", (Provider("local", "Local", ()),))
    submissions = []
    opened, closed, failures = [], [], []

    def submit(work, complete, code):
        submissions.append(code)

        # Match asynchronous catalog delivery without real configuration I/O;
        # this test exercises real native key, modal and notebook behavior.
        def deliver():
            try:
                complete(work())
            except Exception as exc:
                failures.append(exc)

        wx.CallAfter(deliver)

    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=False,
        closing=False,
        prepare_dialog=lambda action, work, complete, code: submit(
            work, complete, code
        ),
    )
    controller = RemoteController(owner, SimpleNamespace(catalog=lambda: catalog))
    controller.ready = controller.writable = True
    controller.enable()
    page, focus = {
        "remotes": (frame.remotes, frame.remotes.table),
        "add_button": (frame.remotes, frame.remotes.buttons["create"]),
        "mounts": (frame.mounts, frame.mounts.table),
        "transfers": (frame.transfers, frame.transfers.table),
        "history": (frame.transfer_history, frame.transfer_history.table),
        "overview": (frame.overview, frame.summary_details),
        # Ctrl+N belongs to text editing inside Activity's text control.
        "activity": (frame.activity, frame.notebook),
    }[origin]
    original_name = RemoteNameDialog.ShowModal
    original_choice = ProviderPicker.ShowModal
    original_form = RemoteForm.ShowModal

    def show(dialog, original, stage):
        opened.append(stage)

        def respond():
            try:
                assert dialog.IsModal()
                assert frame.notebook.GetCurrentPage() == page
                target = wx.Window.FindFocus()
                assert target and dialog.IsDescendant(target)
                if stage == "name":
                    assert target == dialog.entry
                    dialog.entry.ChangeValue("new-remote")
                elif stage == "provider":
                    assert target == dialog.search
                    dialog.search.SetValue("LOCAL")
                key = win32con.VK_ESCAPE if stage == cancel_at else win32con.VK_RETURN
                # Release synthetic Ctrl before the next native key dispatch.
                with keyboard_modifiers():
                    post_key(target, key)
            except BaseException as exc:
                failures.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(respond)

        # Bound the native modal loop even if key dispatch regresses.
        def expired():
            failures.append(AssertionError("Native dialog did not handle its key"))
            dialog.EndModal(wx.ID_CANCEL)

        timeout = wx.CallLater(4000, expired)
        try:
            result = original(dialog)
        finally:
            timeout.Stop()
        assert result == (wx.ID_CANCEL if stage == cancel_at else wx.ID_OK)
        closed.append(stage)
        return result

    monkeypatch.setattr(
        RemoteNameDialog,
        "ShowModal",
        lambda dialog: show(dialog, original_name, "name"),
    )
    monkeypatch.setattr(
        ProviderPicker,
        "ShowModal",
        lambda dialog: show(dialog, original_choice, "provider"),
    )
    monkeypatch.setattr(
        RemoteForm, "ShowModal", lambda dialog: show(dialog, original_form, "form")
    )
    frame.Show()
    frame.Raise()
    frame.notebook.SetSelection(frame.notebook.FindPage(page))
    app.Yield()
    focus.SetFocus()
    app.Yield()
    try:
        assert wx.Window.FindFocus() == focus, focus_state(focus)
        with keyboard_modifiers((win32con.VK_CONTROL, win32con.VK_LCONTROL)):
            post_key(focus, ord("N"))
            pump(app, lambda: cancel_at in closed or bool(failures))
        if failures:
            raise failures[0]
        app.Yield()
        stages = ["name", "provider", "form"]
        assert opened == stages[: stages.index(cancel_at) + 1]
        assert submissions == ["configuration"], "Escape must not mutate configuration"
        assert frame.notebook.GetCurrentPage() == page
        assert wx.Window.FindFocus() == focus, focus_state(focus)
        assert focus.IsShownOnScreen()
        if focus != frame.notebook:
            checked = []
            with keyboard_modifiers():
                post_key(focus, win32con.VK_TAB)
                after_native_messages(lambda: checked.append(wx.Window.FindFocus()))
                pump(app, lambda: bool(checked))
            assert checked[0] and checked[0] != focus
            assert checked[0] == frame.notebook or page.IsDescendant(checked[0])
            assert checked[0].IsShownOnScreen()
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("stage", ["provider", "form"])
@pytest.mark.parametrize("unavailable", ["hidden", "disabled", "destroyed"])
def test_closed_dialog_does_not_focus_unavailable_origin(
    app, monkeypatch, language, stage, unavailable
):
    frame = MainFrame(Translation(language), language)
    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=False,
        closing=False,
        configuration=None,
    )
    workflow = RemoteController(owner, SimpleNamespace()).workflows
    catalog = ProviderCatalog("fixture-config", (Provider("local", "Local", ()),))
    focus = frame.transfers.table
    dialog_class = ProviderPicker if stage == "provider" else RemoteForm
    original = dialog_class.ShowModal
    closed = []

    def show(dialog):
        def cancel():
            if unavailable == "hidden":
                frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
            elif unavailable == "disabled":
                focus.Enable(False)
            else:
                focus.Destroy()
            dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(cancel)
        return original(dialog)

    monkeypatch.setattr(dialog_class, "ShowModal", show)
    frame.Show()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    app.Yield()
    focus.SetFocus()
    app.Yield()
    try:
        assert wx.Window.FindFocus() == focus, focus_state(focus)

        def open_dialog():
            if stage == "provider":
                workflow.choose_provider(catalog, "new-remote")
            else:
                from btclone.domain.remotes import RemoteEditor

                workflow.form(
                    RemoteEditor(None, catalog.providers[0], {}),
                    initial_name="new-remote",
                )
            closed.append(True)

        wx.CallAfter(open_dialog)
        pump(app, lambda: bool(closed))
        app.Yield()
        current = wx.Window.FindFocus()
        assert current != focus
        assert current and current.IsShownOnScreen() and current.IsEnabled()
    finally:
        frame.Destroy()
        app.Yield()
