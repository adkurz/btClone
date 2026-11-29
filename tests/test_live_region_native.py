"""Listen for the real Windows event from the native status control."""

import ctypes
import os
from ctypes import wintypes

import pytest
import wx
from test_native import app as app
from test_native import pump

from btclone.infrastructure import live_region
from btclone.ui.live_region import LiveRegion

pytestmark = pytest.mark.native


def fail_notification(_hwnd, _text):
    raise OSError("test notification failure")


def test_live_region_event_is_used_when_notification_fails(app, monkeypatch):
    monkeypatch.setattr(live_region, "announce_text", fail_notification)
    frame = wx.Frame(None)
    region = LiveRegion(frame)
    focus = wx.Button(frame, label="Keep focus")
    layout = wx.BoxSizer(wx.VERTICAL)
    layout.Add(region, 0, wx.EXPAND)
    layout.Add(focus)
    frame.SetSizer(layout)
    frame.Show()
    focus.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() is focus

    event_id = 0x8019  # EVENT_OBJECT_LIVEREGIONCHANGED
    hwnd = region.GetHandle()
    events = []
    callback_type = ctypes.WINFUNCTYPE(
        None,
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.HWND,
        wintypes.LONG,
        wintypes.LONG,
        wintypes.DWORD,
        wintypes.DWORD,
    )

    @callback_type
    def received(_hook, event, window, object_id, child_id, _thread, _timestamp):
        if window == hwnd:
            events.append((event, object_id, child_id, region.GetLabelText()))

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    hook_events = user32.SetWinEventHook
    hook_events.argtypes = (
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HMODULE,
        callback_type,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
    )
    hook_events.restype = wintypes.HANDLE
    unhook_events = user32.UnhookWinEvent
    unhook_events.argtypes = (wintypes.HANDLE,)
    unhook_events.restype = wintypes.BOOL
    hook = hook_events(event_id, event_id, None, received, os.getpid(), 0, 0)
    try:
        assert hook
        region.set_text("Loading")
        pump(app, lambda: bool(events))
        assert events == [(event_id, -4, 0, "Loading")]
        region.set_text("Loading")
        region.set_text("")
        assert not region.IsShown()
        region.set_text("Updated")
        pump(app, lambda: len(events) >= 2)
        assert events == [(event_id, -4, 0, "Loading"), (event_id, -4, 0, "Updated")]
        assert wx.Window.FindFocus() is focus
    finally:
        if hook:
            unhook_events(hook)
        frame.Destroy()
        app.Yield()


def test_only_new_nonempty_text_sends_a_notification(app, monkeypatch):
    published = []
    announce_text = live_region.announce_text

    def announce(hwnd, text):
        announce_text(hwnd, text)
        published.append((hwnd, text))

    fallback = []
    monkeypatch.setattr(live_region, "announce_text", announce)
    monkeypatch.setattr(live_region, "announce_change", fallback.append)
    frame = wx.Frame(None)
    try:
        region = LiveRegion(frame)
        frame.Show()
        region.set_text("Loading")
        region.set_text("Loading")
        region.set_text("")
        region.set_text("Updated")
        assert published == [
            (region.GetHandle(), "Loading"),
            (region.GetHandle(), "Updated"),
        ]
        assert not fallback
    finally:
        frame.Destroy()
        app.Yield()


def test_native_status_stays_visible_when_announcement_fails(app, monkeypatch, caplog):
    def fail(_hwnd):
        raise OSError("test annotation failure")

    published = []
    monkeypatch.setattr(live_region, "register", fail)
    monkeypatch.setattr(live_region, "announce_text", fail_notification)
    monkeypatch.setattr(live_region, "announce_change", published.append)
    frame = wx.Frame(None)
    try:
        region = LiveRegion(frame)
        frame.Show()
        region.set_text("Loading")
        assert region.IsShownOnScreen() and region.GetLabelText() == "Loading"
        assert not published
        assert "could not register" in caplog.text
    finally:
        frame.Destroy()
        app.Yield()
