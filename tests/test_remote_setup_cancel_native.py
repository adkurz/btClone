"""Cancelling any stage of Add remote preserves the active page and configuration."""

from types import SimpleNamespace

import pytest
import wx
from native_setup_helpers import click
from test_native import app as app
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


STAGES = (RemoteNameDialog, ProviderPicker, RemoteForm)


@pytest.mark.parametrize("cancel_at", STAGES)
def test_cancel_remote_setup_preserves_page_and_configuration(
    app, monkeypatch, cancel_at
):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    catalog = ProviderCatalog("fixture-config", (Provider("local", "Local", ()),))
    submissions = []
    closed, failures = [], []

    def prepare(action, work, complete, code):
        submissions.append((action, code))
        wx.CallAfter(complete, work())

    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=False,
        closing=False,
        directory_picker=None,
        prepare_dialog=prepare,
    )
    controller = RemoteController(owner, SimpleNamespace(catalog=lambda: catalog))
    controller.ready = controller.writable = True
    controller.enable()
    original = wx.Dialog.ShowModal

    def show(dialog):
        result = wx.ID_CANCEL if isinstance(dialog, cancel_at) else wx.ID_OK

        def respond():
            try:
                assert dialog.IsModal()
                assert frame.notebook.GetCurrentPage() == frame.transfers
                if isinstance(dialog, RemoteNameDialog):
                    dialog.entry.ChangeValue("new-remote")
                elif isinstance(dialog, ProviderPicker):
                    dialog.search.SetValue("LOCAL")
                button = dialog.FindWindow(result)
                assert button.IsEnabled() and button.IsShownOnScreen()
                click(button)
            except BaseException as exc:
                failures.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        def expired():
            failures.append(AssertionError("Remote setup did not close"))
            dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(respond)
        timeout = wx.CallLater(4000, expired)
        try:
            response = original(dialog)
        finally:
            timeout.Stop()
        closed.append((type(dialog), response))
        return response

    for stage in STAGES:
        monkeypatch.setattr(stage, "ShowModal", show)
    frame.Show()
    try:
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
        frame.ProcessWindowEvent(
            wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions["remote_create"])
        )
        pump(
            app,
            lambda: any(stage is cancel_at for stage, _ in closed) or bool(failures),
        )
        if failures:
            raise failures[0]
        app.Yield()
        expected = [(stage, wx.ID_OK) for stage in STAGES[: STAGES.index(cancel_at)]]
        assert closed == [*expected, (cancel_at, wx.ID_CANCEL)]
        assert submissions == [("remote_create", "configuration")]
        assert frame.notebook.GetCurrentPage() == frame.transfers
    finally:
        frame.Destroy()
        app.Yield()
