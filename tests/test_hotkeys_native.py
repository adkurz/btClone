"""Real Windows registrations and native bilingual preferences/WM_HOTKEY delivery."""

import pytest
import win32api
import win32con
import wx
from native_keyboard_helpers import keyboard_modifiers, post_key
from test_native import app as app
from test_native import pump
from test_preferences_native import click, modal
from test_preferences_native import owner as owner

from btclone.domain.hotkeys import DEFAULT_TOGGLE_HOTKEY, Hotkey
from btclone.domain.models import Appearance, Issue, Language, OperationError
from btclone.infrastructure.hotkeys import WindowHotkey
from btclone.ui.hotkey_text import HotkeyText

pytestmark = [
    pytest.mark.native,
    pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN]),
]


def post_hotkey(owner, identity=None):
    binding = owner.desktop.hotkey.binding
    win32api.PostMessage(
        owner.frame.GetHandle(), win32con.WM_HOTKEY, identity or binding.active[0], 0
    )


def activate(owner, value="CTRL+SHIFT+ALT+F23"):
    binding = owner.desktop.hotkey.binding
    binding.prepare(Hotkey.parse(value))
    binding.commit()
    return binding


def test_native_toggle_modal_guards_focus_and_cleanup(app, owner):
    binding = activate(owner)
    frame = owner.frame
    frame.activity_text.SetFocus()
    app.Yield()
    post_hotkey(owner)
    pump(app, lambda: not frame.IsShown())
    assert not owner.closing
    post_hotkey(owner)
    pump(app, frame.IsShown)
    assert frame.notebook.GetCurrentPage() == frame.activity
    assert wx.Window.FindFocus() == frame.activity_text
    frame.Iconize(True)
    post_hotkey(owner)
    pump(app, lambda: not frame.IsIconized())
    guard = wx.Dialog(frame, title="Modal guard")
    results = []

    def check():
        post_hotkey(owner)
        wx.CallLater(50, finish)

    def finish():
        results.append((frame.IsShown(), guard.IsModal()))
        guard.EndModal(wx.ID_CANCEL)

    wx.CallAfter(check)
    try:
        guard.ShowModal()
        assert results == [(True, True)]
    finally:
        guard.Destroy()
    owner.closing = True
    event = wx.KeyEvent(wx.EVT_HOTKEY.typeId)
    event.SetId(binding.active[0])
    owner.desktop.hotkey.pressed(event)
    assert frame.IsShown()
    frame.Hide()
    owner.desktop.hotkey.pressed(event)
    assert not frame.IsShown()
    owner.closing = False
    owner.desktop.restore()
    competitor = wx.Frame(None)
    other = WindowHotkey(competitor.GetHandle())
    try:
        with pytest.raises(OperationError):
            other.prepare(binding.active[1])
        saved = binding.active[1]
        binding.close()
        other.prepare(saved)
        other.commit()
    finally:
        other.close()
        competitor.Destroy()


def test_conflict_failed_save_retry_reopen_and_cancel(app, owner, monkeypatch):
    binding = activate(owner)
    old = binding.active
    competitor = wx.Frame(None)
    other = WindowHotkey(competitor.GetHandle())
    other.prepare(Hotkey.parse("CTRL+SHIFT+ALT+F22"))
    other.commit()
    store = owner.service.store
    save = store.save
    initial = store.load()
    candidate = "CTRL+SHIFT+ALT+F21"

    def fail(settings):
        raise OperationError(Issue.STATE_STORAGE)

    def edit():
        view = owner.frame.preferences_window
        view.show_shortcuts()
        children = list(view.shortcuts.GetChildren())
        assert isinstance(children[children.index(view.hotkey.text) - 1], wx.StaticText)
        view.hotkey.text.SetValue("C")
        view.notebook.SetSelection(0)
        click(view.apply)
        assert not view.pending and binding.active == old
        assert owner.desktop.hotkey.issue == Issue.HOTKEY_INVALID
        assert view.notebook.GetCurrentPage() == view.shortcuts
        assert wx.Window.FindFocus() == view.hotkey.text
        view.hotkey.text.SetValue("CTRL+SHIFT+ALT+F22")
        view.notebook.SetSelection(0)
        click(view.apply)
        assert not view.pending and binding.active == old
        assert owner.desktop.hotkey.issue == Issue.HOTKEY_UNAVAILABLE
        assert view.notebook.GetCurrentPage() == view.shortcuts
        assert wx.Window.FindFocus() == view.hotkey.text
        view.hotkey.text.SetValue(candidate)
        monkeypatch.setattr(store, "save", fail)
        monkeypatch.setattr("btclone.ui.controller.show_error", lambda *args: None)
        click(view.apply)
        yield lambda: not view.pending
        assert binding.active == old and binding.candidate is None
        assert store.load() == initial
        monkeypatch.setattr(store, "save", save)
        click(view.apply)
        yield lambda: not view.pending
        assert str(binding.active[1]) == candidate
        assert store.load().toggle_window_hotkey == candidate
        view.hotkey.text.SetValue("CTRL+SHIFT+ALT+F20")
        click(view.cancel)

    try:
        modal(owner, edit())

        def reopen():
            view = owner.frame.preferences_window
            assert view.hotkey.text.GetValue() == HotkeyText(
                owner.frame.translation.gettext
            ).format(Hotkey.parse(candidate))
            click(view.cancel)
            yield lambda: True

        modal(owner, reopen())
        assert str(binding.active[1]) == candidate
        assert store.load().toggle_window_hotkey == candidate
    finally:
        other.close()
        competitor.Destroy()


def test_record_shortcut_and_cancel_recording(app, owner):
    binding = activate(owner)
    labels = HotkeyText(owner.frame.translation.gettext)

    def edit():
        view = owner.frame.preferences_window
        view.show_shortcuts()
        original = view.hotkey.text.GetValue()
        click(view.hotkey.record)
        event = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
        event.SetKeyCode(wx.WXK_ESCAPE)
        view.GetEventHandler().ProcessEvent(event)
        assert not view.hotkey.recording and view.IsModal()
        assert view.hotkey.text.GetValue() == original
        click(view.hotkey.record)
        yield lambda: wx.Window.FindFocus() == view.hotkey.text
        with keyboard_modifiers((win32con.VK_CONTROL, win32con.VK_SHIFT)):
            post_key(view.hotkey.text, ord("J"))
            yield lambda: not view.hotkey.recording
        assert view.hotkey.text.GetValue() == labels.format(
            Hotkey.parse("CTRL+SHIFT+J")
        )
        assert not view.hotkey.recording and view.apply.IsEnabled()
        assert wx.Window.FindFocus() == view.hotkey.record
        with keyboard_modifiers():
            post_key(view.hotkey.record, win32con.VK_TAB)
            yield lambda: wx.Window.FindFocus() == view.hotkey.default
        click(view.hotkey.record)
        post_hotkey(owner)
        yield lambda: not view.hotkey.recording
        assert view.hotkey.text.GetValue() == labels.format(binding.active[1])
        assert wx.Window.FindFocus() == view.hotkey.record
        click(view.hotkey.record)
        with keyboard_modifiers():
            post_key(view.hotkey.text, win32con.VK_TAB)
            yield lambda: not view.hotkey.recording
        assert view.IsModal()
        assert view.hotkey.text.GetValue() == labels.format(binding.active[1])
        click(view.hotkey.default)
        assert view.hotkey.text.GetValue() == labels.format(
            Hotkey.parse(DEFAULT_TOGGLE_HOTKEY)
        )
        click(view.cancel)
        yield lambda: True

    modal(owner, edit())


def test_localized_input_apply_registration_and_reopen(app, owner, language):
    candidate = "CTRL+SHIFT+ALT+PAGEDOWN"
    displayed = (
        "Strg+Umschalt+Alt+Bild ab"
        if language == Language.GERMAN
        else "Ctrl+Shift+Alt+Page Down"
    )
    default = (
        "Strg+Umschalt+Alt+C" if language == Language.GERMAN else "Ctrl+Shift+Alt+C"
    )

    def edit():
        view = owner.frame.preferences_window
        view.show_shortcuts()
        assert view.hotkey.text.GetValue() == default
        assert not view.apply.IsEnabled()
        view.hotkey.text.SetValue(displayed.lower())
        _, _, _, _, hotkey, appearance = view.values()
        assert hotkey == candidate
        assert appearance == Appearance.SYSTEM
        click(view.apply)
        yield lambda: not view.pending
        assert not view.apply.IsEnabled()
        assert view.hotkey.text.GetValue() == displayed
        assert str(owner.desktop.hotkey.binding.active[1]) == candidate
        assert owner.service.store.load().toggle_window_hotkey == candidate
        click(view.cancel)

    modal(owner, edit())

    def reopen():
        view = owner.frame.preferences_window
        assert view.hotkey.text.GetValue() == displayed
        assert not view.apply.IsEnabled()
        view.show_shortcuts()
        click(view.hotkey.default)
        assert view.hotkey.text.GetValue() == default
        _, _, _, _, hotkey, appearance = view.values()
        assert hotkey == DEFAULT_TOGGLE_HOTKEY
        assert appearance == Appearance.SYSTEM
        click(view.cancel)
        yield lambda: True

    modal(owner, reopen())
    assert owner.service.store.load().toggle_window_hotkey == candidate


def test_unavailable_saved_shortcut_can_be_retried_without_edit(app, owner):
    binding = owner.desktop.hotkey.binding
    binding.close()
    other_frame = wx.Frame(None)
    other = WindowHotkey(other_frame.GetHandle())
    saved = owner.service.settings
    other.prepare(Hotkey.parse(saved.toggle_window_hotkey))
    other.commit()
    try:
        assert not owner.desktop.hotkey.prepare(saved.toggle_window_hotkey)
        assert binding.active is None
        assert owner.events[-1].issue == Issue.HOTKEY_UNAVAILABLE
        other.close()

        def retry():
            view = owner.frame.preferences_window
            assert view.repair and view.values() == view.baseline
            assert view.apply.IsEnabled()
            click(view.apply)
            yield lambda: not view.pending
            assert not view.repair
            assert str(binding.active[1]) == saved.toggle_window_hotkey
            click(view.cancel)

        modal(owner, retry())
    finally:
        other.close()
        other_frame.Destroy()
