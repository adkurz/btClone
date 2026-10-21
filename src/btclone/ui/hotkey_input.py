"""Native, labeled shortcut editing and keyboard recording, inspired by btText."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.domain.hotkeys import DEFAULT_TOGGLE_HOTKEY, MODIFIER_KEYS, Hotkey
from btclone.domain.models import Issue
from btclone.ui.hotkey_text import HotkeyText
from btclone.ui.messages import issue_text
from btclone.ui.summary import Summary

if TYPE_CHECKING:
    from btclone.ui.preferences_dialog import PreferencesDialog


class HotkeyInput:
    def __init__(
        self,
        dialog: PreferencesDialog,
        parent: wx.Window,
        content: wx.Sizer,
        _: Callable[[str], str],
        margin: int,
    ) -> None:
        self.dialog, self._ = dialog, _
        self.labels = HotkeyText(_)
        self.recording = False
        content.Add(
            wx.StaticText(parent, label=_("&Global shortcut to show or hide btClone")),
            0,
            wx.LEFT | wx.RIGHT,
            margin,
        )
        self.text = wx.TextCtrl(
            parent, value=self.labels.format(Hotkey.parse(DEFAULT_TOGGLE_HOTKEY))
        )
        self.text.SetMaxLength(100)
        content.Add(self.text, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        self.record = wx.Button(parent, label=_("&Record shortcut"))
        self.default = wx.Button(parent, label=_("Use &default shortcut"))
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(self.record, 0, wx.RIGHT, margin)
        row.Add(self.default)
        content.Add(row, 0, wx.LEFT | wx.RIGHT, margin)
        self.status = Summary(parent)
        content.Add(self.status, 0, wx.EXPAND | wx.ALL, margin)
        self.record.Bind(wx.EVT_BUTTON, self.start)
        self.default.Bind(wx.EVT_BUTTON, self.reset)
        self.text.Bind(wx.EVT_TEXT, dialog._changed)
        # Native controls can deliver key-down/navigation without a dialog
        # char-hook event (including posted Windows messages in our driver).
        parent.Bind(wx.EVT_CHAR_HOOK, dialog._key)
        self.text.Bind(wx.EVT_KEY_DOWN, dialog._key)
        parent.Bind(wx.EVT_NAVIGATION_KEY, self.navigate)

    def start(self, event: wx.CommandEvent | None = None) -> None:
        self.recording = True
        self.status.set_text(
            self._(
                "Press a shortcut. Escape cancels recording; Tab leaves recording and moves focus. Choose Apply or OK to activate it."
            )
        )
        self.text.SetFocus()

    def reset(self, event: wx.CommandEvent | None = None) -> None:
        self.recording = False
        self.text.SetValue(self.labels.format(Hotkey.parse(DEFAULT_TOGGLE_HOTKEY)))
        self.status.set_text(self._("Choose Apply or OK to activate the shortcut."))

    def captured(self, hotkey: Hotkey) -> None:
        self.recording = False
        self.text.SetValue(self.labels.format(hotkey))
        self.status.set_text(self._("Choose Apply or OK to activate the shortcut."))
        self.record.SetFocus()

    def value(self) -> str:
        """Return canonical input; retain invalid drafts for explicit validation."""
        value = self.text.GetValue()
        try:
            return str(self.labels.parse(value))
        except ValueError:
            return value

    def load(self, value: str) -> None:
        """Display a saved portable shortcut without marking the draft changed."""
        self.text.ChangeValue(self.labels.format(Hotkey.parse(value)))

    def key(self, event: wx.KeyEvent) -> bool:
        if not self.recording:
            return False
        code, raw = event.GetKeyCode(), event.GetRawKeyCode()
        if code in (wx.WXK_ESCAPE, wx.WXK_TAB) or (
            event.AltDown() and code == wx.WXK_F4
        ):
            self.cancel_recording()
            if code != wx.WXK_ESCAPE:
                event.Skip()
            return True
        if raw in MODIFIER_KEYS or code in (
            wx.WXK_CONTROL,
            wx.WXK_SHIFT,
            wx.WXK_ALT,
            wx.WXK_WINDOWS_LEFT,
            wx.WXK_WINDOWS_RIGHT,
        ):
            return True
        modifiers = (
            (2 if event.ControlDown() else 0)
            | (4 if event.ShiftDown() else 0)
            | (1 if event.AltDown() else 0)
            | (8 if event.MetaDown() else 0)
        )
        try:
            # Raw Windows VK values retain OEM keys and Ctrl+letter identity.
            if not raw:
                raw = (
                    ord("A") + code - 1
                    if event.ControlDown() and 1 <= code <= 26
                    else code
                )
                if wx.WXK_F1 <= code <= wx.WXK_F24:
                    raw = 0x70 + code - wx.WXK_F1
            self.captured(Hotkey(raw, modifiers))
        except ValueError:
            self.recording = False
            self.status.set_text(issue_text(Issue.HOTKEY_INVALID, self._))
        return True

    def cancel_recording(self) -> None:
        """End capture when navigation leaves its field or preferences page."""
        if self.recording:
            self.recording = False
            self.status.set_text(self._("Shortcut recording cancelled."))

    def navigate(self, event: wx.NavigationKeyEvent) -> None:
        self.cancel_recording()
        event.Skip()

    def enable(self, enabled: bool) -> None:
        for control in (self.text, self.record, self.default):
            control.Enable(enabled)
        if not enabled:
            self.recording = False
