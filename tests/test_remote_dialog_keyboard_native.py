"""Global Add remote opens from the visible page and Escape cancels it."""

from types import SimpleNamespace

import pytest
import win32con
import wx
from native_keyboard_helpers import (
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
def test_ctrl_n_opens_and_escape_cancels_remote_setup(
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
        directory_picker=None,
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
                if stage == "name":
                    target = dialog.entry
                    dialog.entry.ChangeValue("new-remote")
                elif stage == "provider":
                    target = dialog.search
                    dialog.search.SetValue("LOCAL")
                else:
                    target = dialog.cancel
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
        assert focus.IsShownOnScreen()
    finally:
        frame.Destroy()
        app.Yield()
