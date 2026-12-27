"""Exercise the directory picker's native hit testing and menu dispatch."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
import wx
from test_native import app as app
from test_native import pump

from btclone.application.remote_browsing import DirectorySession
from btclone.domain.models import Language
from btclone.domain.remote_directory import Directory
from btclone.infrastructure.localization import Translation
from btclone.ui.directory_picker import DirectoryWorker
from btclone.ui.remote_directory_dialog import DirectoryDialog


@pytest.mark.native
def test_directory_context_targets_visible_row_or_ignores_empty_space(app, monkeypatch):
    session = Mock(spec=DirectorySession)
    session.remote = Mock()
    session.remote.name = "picker"
    session.cancel = Mock()
    session.read.return_value = Directory("base", ("Alpha", "Beta", "Delta"), True)
    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = DirectoryWorker(executor, session)
        dialog = DirectoryDialog(
            None, Translation(Language.ENGLISH), worker, "Choose", "base", transfer=True
        )
        table = dialog.table
        finish = Mock()
        monkeypatch.setattr(dialog, "finish", finish)
        shown = []

        def choose(menu):
            shown.append((table.selected(), table.GetFocusedItem()))
            (item,) = menu.GetMenuItems()
            menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

        def context(position=wx.DefaultPosition):
            event = wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId(), position)
            event.SetEventObject(table)
            table.ProcessWindowEvent(event)

        monkeypatch.setattr(table, "PopupMenu", choose)
        try:
            dialog.Show()
            pump(app, lambda: dialog.select.IsEnabled())
            dialog.filter.SetValue("ta")
            assert table.rows == ("Beta", "Delta") and table.selected() == "Beta"
            rect = table.GetItemRect(1)
            second = table.ClientToScreen(wx.Point(rect.x + 8, rect.y + 8))
            empty = table.ClientToScreen(wx.Point(8, table.GetClientSize().height - 8))
            context(empty)
            assert not shown and not table.selected()
            context()
            assert not shown
            finish.assert_not_called()

            for keyboard in (False, True):
                table.choose(0)
                if keyboard:
                    table.Focus(1)
                    context()
                else:
                    context(second)
                assert shown == [("Delta", 1)]
                assert dialog.result == "base/Delta"
                finish.assert_called_once_with(wx.ID_OK)
                shown.clear()
                finish.reset_mock()

            dialog.path.SetValue("unopened")
            context(second)
            context()
            assert not shown
            finish.assert_not_called()
        finally:
            worker.close()
            dialog.Destroy()
            app.Yield()
