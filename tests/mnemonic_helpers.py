"""Check native mnemonic scopes, including labels and stock dialog buttons."""

import re
from collections.abc import Iterable

import wx


def assert_unique_mnemonics(labels: Iterable[str]) -> None:
    """A literal && is text; a single & selects one case-insensitive key."""
    used: dict[str, str] = {}
    for label in labels:
        caption = label.split("\t")[0].replace("&&", "")
        keys = re.findall(r"&(.)", caption)
        assert len(keys) <= 1, f"Multiple mnemonics: {label!r}"
        assert not caption.endswith("&"), f"Dangling mnemonic: {label!r}"
        for key in keys:
            key = key.casefold()
            assert key not in used, f"Alt+{key}: {used.get(key)!r} / {label!r}"
            used[key] = label


def control_labels(window: wx.Window) -> list[str]:
    """Collect visible captions, excluding editable/user-supplied control values."""
    result = []
    for child in window.GetChildren():
        if not child.IsShown() or isinstance(child, wx.TopLevelWindow):
            continue
        if isinstance(child, (wx.StaticText, wx.Button, wx.CheckBox)):
            result.append(child.GetLabel())
        result.extend(control_labels(child))
    return result


def assert_menu_mnemonics(menu: wx.Menu) -> None:
    items = [item for item in menu.GetMenuItems() if not item.IsSeparator()]
    assert_unique_mnemonics(item.GetItemLabel() for item in items)
    for item in items:
        if submenu := item.GetSubMenu():
            assert_menu_mnemonics(submenu)
