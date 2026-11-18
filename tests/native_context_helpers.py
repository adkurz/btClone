"""Dispatch a native list context command without a blocking popup."""

import wx
from pytest import MonkeyPatch


def context_command(monkeypatch: MonkeyPatch, table: wx.ListCtrl, caption: str) -> None:
    invoked = False
    available = []

    def choose(menu: wx.Menu) -> None:
        nonlocal invoked
        for item in menu.GetMenuItems():
            if item.IsEnabled() and not item.IsSeparator():
                label = item.GetItemLabel()
                available.append(label)
                if label == caption:
                    invoked = menu.ProcessEvent(
                        wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId())
                    )
                    return

    with monkeypatch.context() as patch:
        patch.setattr(table, "PopupMenu", choose)
        event = wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId())
        event.SetEventObject(table)
        table.ProcessWindowEvent(event)
    assert invoked, f"Could not dispatch {caption!r}. Enabled commands: {available!r}"
