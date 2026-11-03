"""Modal test driving waits for real visibility and cleans up failed steps."""

import time
from types import SimpleNamespace

import pytest
import win32api
import win32con
import wx
from native_keyboard_helpers import MODIFIERS, keyboard_modifiers
from test_native import app as app
from test_native import pump
from test_preferences_native import click, modal
from test_preferences_native import owner as owner

from btclone.domain.models import Language

pytestmark = pytest.mark.native


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_driver_waits_for_delayed_modal_open(app, owner):
    view = owner.frame.preferences_window
    ready, observed = [], []
    opening = wx.CallLater(75, lambda: ready.append(True))
    # Bound cleanup even with the old driver, which consumes the step while the
    # dialog is hidden and consequently has no step left to dismiss ShowModal.
    fallback = wx.CallLater(500, lambda: view.IsModal() and click(view.cancel))

    def open_later():
        pump(app, lambda: bool(ready))
        owner.desktop.open_preferences()

    def edit():
        observed.append(view.IsModal() and view.IsShownOnScreen())
        assert observed == [True], "Driver ran before the modal dialog was shown"
        click(view.cancel)
        yield lambda: not view.IsModal()

    try:
        modal(owner, edit(), open_later)
        assert observed == [True]
    finally:
        opening.Stop()
        fallback.Stop()


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_timeout_reports_wait_and_closes_suspended_modifier_scope(
    app, owner, monkeypatch
):
    original = win32api.GetKeyboardState()
    elapsed = [0]
    real_clock = time.monotonic
    monkeypatch.setattr(
        "test_preferences_native.time",
        SimpleNamespace(monotonic=lambda: real_clock() + elapsed[0]),
    )
    closed = []
    private = "Private-preferences-driver-value"

    def edit():
        owner.frame.preferences_window.hotkey.text.SetValue(private)
        try:
            with keyboard_modifiers((win32con.VK_SHIFT, win32con.VK_LSHIFT)):
                elapsed[0] = 11
                yield lambda: False
        finally:
            closed.append(True)

    # Retain the generator so garbage collection cannot accidentally perform
    # the cleanup that belongs to the driver itself.
    steps = edit()
    try:
        with pytest.raises(
            AssertionError, match="Preferences driver timed out"
        ) as error:
            modal(owner, steps)
        assert closed == [True]
        restored = win32api.GetKeyboardState()
        assert tuple(restored[key] for key in MODIFIERS) == tuple(
            original[key] for key in MODIFIERS
        )
        message = str(error.value)
        assert "waiting_at" in message and "focus" in message
        assert "test_preferences_driver_native.py" in message
        assert private not in message
    finally:
        steps.close()
