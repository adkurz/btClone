"""Real relocated rclone discovery through the native selector in English."""

import shutil
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import wx
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.models import Issue, Language, OperationError, State
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("page", ["overview", "remotes", "mounts", "transfers"])
@pytest.mark.parametrize("available_at_start", [False, True])
def test_check_again_finds_relocated_rclone_without_switching(
    workspace, external_rclone, language, page, available_at_start, monkeypatch
):
    workspace.mkdir(parents=True)
    old = workspace / "old" / "rclone.exe"
    old.parent.mkdir()
    shutil.copyfile(external_rclone, old)
    cancel = threading.Event()
    store = SqliteSettings(workspace / "settings")
    service = PreferencesService(store, WindowsDependencies(cancel))
    original = service.select(str(old))
    new = workspace / "new ä" / "rclone.exe"
    new.parent.mkdir()
    old.rename(new)
    monkeypatch.setenv("PATH", str(old.parent))
    search_path = [str(new.parent if available_at_start else old.parent)]
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.current_search_path",
        lambda: search_path[0],
    )
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda _: ()
    )
    logger = activity_logger(workspace)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    frame.Show()
    try:
        owner.start()
        pump(app, lambda: not owner.busy)
        assert owner.view.IsShown()
        assert owner.selected.state == State.MISSING
        if available_at_start:
            assert [item.path for item in owner.candidates] == [str(old), str(new)]
            assert owner.candidates[1].state == State.READY
            assert owner.view.rclone_list.GetItemCount() == 2
        else:
            assert owner.candidates == (owner.selected,)
        assert owner.selected.path == str(old)
        assert store.load().selected == original
        assert owner.view.rclone_list.GetFirstSelected() == -1
        assert not owner.view.buttons["select"].IsEnabled()
        frame.notebook.SetSelection(frame.notebook.FindPage(getattr(frame, page)))

        def wrong_refresh(*args):
            pytest.fail("The selector recheck was routed to the underlying tab")

        # Enable real production routing while isolating unrelated tab services.
        owner.remotes = SimpleNamespace(refresh=wrong_refresh, enable=lambda: None)
        owner.mounts = SimpleNamespace(
            reload=wrong_refresh,
            enable=lambda: None,
            poll=lambda: None,
            service=SimpleNamespace(take_configuration_view=lambda: None),
        )
        owner.transfers = SimpleNamespace(
            recovery=SimpleNamespace(refresh=wrong_refresh),
            enable=lambda: None,
            poll=lambda: None,
            service=SimpleNamespace(take_configuration_view=lambda: None),
        )

        def recheck():
            button = owner.view.buttons["refresh"]
            button.SetFocus()
            event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
            button.GetEventHandler().ProcessEvent(event)
            assert owner.discovering
            pump(app, lambda: not owner.discovering and not owner.busy)
            assert wx.Window.FindFocus() == button

        # Windows PATH changes while the inherited process PATH stays stale.
        search_path[0] = str(new.parent)
        recheck()
        assert [item.path for item in owner.candidates] == [str(old), str(new)]
        assert [item.state for item in owner.candidates] == [State.MISSING, State.READY]
        assert owner.selected.path == str(old)
        assert store.load().selected == original
        assert not owner.view.buttons["select"].IsEnabled()
        table = owner.view.rclone_list
        assert table.GetItemCount() == 2
        assert table.GetFirstSelected() == -1
        table.Select(1)
        table.Focus(1)
        recheck()
        assert table.GetItemText(table.GetFirstSelected(), 2) == str(new)
        assert store.load().selected == original

        # Removing the result from PATH also clears its highlight.
        search_path[0] = str(old.parent)
        recheck()
        assert owner.candidates == (owner.selected,)
        assert table.GetFirstSelected() == -1
        assert not owner.view.buttons["select"].IsEnabled()
        search_path[0] = str(new.parent)
        recheck()
        assert table.GetFirstSelected() == -1
        table.Select(1)
        table.Focus(1)
        app.Yield()
        button = owner.view.buttons["select"]
        assert button.IsEnabled()
        event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
        button.GetEventHandler().ProcessEvent(event)
        pump(app, lambda: not owner.busy)
        assert owner.selected.path == str(new)
        assert store.load().selected.path == str(new)
        assert table.GetItemText(1) != owner.selected.version
        assert not button.IsEnabled()
        restarted = PreferencesService(
            SqliteSettings(workspace / "settings"), service.probe
        )
        assert restarted.discover().selected.path == str(new)

        def unavailable_path():
            raise OperationError(Issue.CHECK_FAILED)

        monkeypatch.setattr(
            "btclone.infrastructure.dependencies.current_search_path", unavailable_path
        )
        error_dialog = Mock()
        monkeypatch.setattr("btclone.ui.controller.show_error", error_dialog)
        recheck()
        error_dialog.assert_called_once()
        assert not owner.discovering
        assert owner.view.search_status.GetLabel()
        assert owner.selected.path == str(new)
        assert store.load().selected.path == str(new)
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        owner.desktop.tray.dispose()
        frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()
