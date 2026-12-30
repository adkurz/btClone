"""Mnemonic uniqueness in actual English windows and native menus."""

from logging import Logger
from types import SimpleNamespace
from uuid import uuid4

import pytest
import wx
from mnemonic_helpers import (
    assert_menu_mnemonics,
    assert_unique_mnemonics,
    control_labels,
)
from test_native import app as app
from test_preferences_native import inspect_preferences

from btclone.domain.models import Language, Settings
from btclone.domain.mounts import MountProfile
from btclone.domain.remotes import Provider, Remote, RemoteEditor
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.config_dialog import ConfigurationDialog, password_dialog
from btclone.ui.frame import MainFrame
from btclone.ui.mount_controller import MountController
from btclone.ui.mount_form import MountForm
from btclone.ui.remote_form import RemoteForm
from btclone.ui.tray import TrayIcon

pytestmark = pytest.mark.native


@pytest.fixture(autouse=True)
def native_locale(app, language):
    """Match the entry point's wx stock-button language as well as gettext."""
    locale = wx.Locale(wx.LANGUAGE_ENGLISH)
    assert locale.IsOk()
    yield
    del locale


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_window_and_menu_mnemonics(app, language):
    translation = Translation(language)
    frame = MainFrame(translation, language)
    configuration = ConfigurationDialog(frame, translation)
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    mount = MountForm(frame, translation, (remote,), selected=remote)
    try:
        assert_unique_mnemonics(control_labels(configuration))
        assert_unique_mnemonics(control_labels(frame.installation_window))

        def check_pages(preferences):
            for i in range(preferences.notebook.GetPageCount()):
                preferences.notebook.SetSelection(i)
                assert_unique_mnemonics(control_labels(preferences.dialog))

        inspect_preferences(translation, Settings(language=language), check_pages)
        assert_unique_mnemonics(control_labels(mount))
        mount.advanced.SetValue(True)
        mount.update_advanced()
        assert_unique_mnemonics(control_labels(mount))
        menu_bar = frame.GetMenuBar()
        headings = [menu_bar.GetMenuLabel(i) for i in range(menu_bar.GetMenuCount())]
        assert_unique_mnemonics(headings)
        for i in range(menu_bar.GetMenuCount()):
            assert_menu_mnemonics(menu_bar.GetMenu(i))
        for i in range(frame.notebook.GetPageCount()):
            # Menu-bar mnemonics share Alt dispatch with the current page.
            assert_unique_mnemonics(
                headings + control_labels(frame.notebook.GetPage(i))
            )
        profile = MountProfile(remote.config_id, str(uuid4()), remote.remote_id, "A&B")
        frame.mounts.rows = (profile,)
        owner = SimpleNamespace(
            frame=frame,
            _=translation.gettext,
            operation_activity=OperationActivity(Logger("tray-mnemonics")),
            busy=False,
            closing=False,
            remotes=None,
        )
        owner.mounts = MountController(owner, SimpleNamespace(processes={}))
        desktop = SimpleNamespace(owner=owner, restore=lambda: None)
        # Exercise the real menu builder without installing a notification icon.
        menu = TrayIcon.CreatePopupMenu(SimpleNamespace(desktop=desktop))
        try:
            assert_menu_mnemonics(menu)
        finally:
            menu.Destroy()
    finally:
        mount.Destroy()
        configuration.Destroy()
        frame.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("backend", ["local", "crypt"])
def test_native_remote_assistant_mnemonics(app, language, backend):
    translation = Translation(language)
    editor = RemoteEditor(None, Provider(backend, backend, ()), {})
    form = RemoteForm(
        None, editor, translation.gettext, on_change_type=lambda form: None
    )
    try:
        for step in range(len(form.pages)):
            form.show_step(step)
            assert_unique_mnemonics(control_labels(form))
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("new", [False, True])
def test_native_password_mnemonics_include_stock_buttons(
    app, monkeypatch, language, new
):
    parent = wx.Frame(None)

    def inspect(dialog):
        assert_unique_mnemonics(control_labels(dialog))
        return wx.ID_CANCEL

    monkeypatch.setattr(wx.Dialog, "ShowModal", inspect)
    try:
        assert password_dialog(parent, Translation(language).gettext, new=new) is None
    finally:
        parent.Destroy()
        app.Yield()
