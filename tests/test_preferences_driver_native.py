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


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_driver_waits_for_delayed_modal_open(app, owner):
    ready, observed = [], []
    opening = wx.CallLater(75, lambda: ready.append(True))

    # Bound cleanup even with the old driver, which consumes the step while the
    # dialog is hidden and consequently has no step left to dismiss ShowModal.
    def cancel():
        if view := owner.frame.preferences_window:
            click(view.cancel)

    fallback = wx.CallLater(500, cancel)

    def open_later():
        pump(app, lambda: bool(ready))
        owner.desktop.open_preferences()

    def edit():
        view = owner.frame.preferences_window
        observed.append(view.dialog.IsModal() and view.dialog.IsShownOnScreen())
        assert observed == [True], "Driver ran before the modal dialog was shown"
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    try:
        modal(owner, edit(), open_later)
        assert observed == [True]
    finally:
        opening.Stop()
        fallback.Stop()


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_timeout_reports_wait_and_closes_suspended_modifier_scope(
    app, owner, monkeypatch
):
    original = None
    elapsed = [0]
    real_clock = time.monotonic
    monkeypatch.setattr(
        "test_preferences_native.time",
        SimpleNamespace(monotonic=lambda: real_clock() + elapsed[0]),
    )
    closed = []
    private = "Private-preferences-driver-value"

    def edit():
        nonlocal original
        owner.frame.preferences_window.hotkey.text.SetValue(private)
        # Opening the modal pumps native input. Compare against the state
        # the modifier scope actually saves, including any intervening key-up.
        original = win32api.GetKeyboardState()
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
        assert original is not None
        restored = win32api.GetKeyboardState()
        assert tuple(restored[key] for key in MODIFIERS) == tuple(
            original[key] for key in MODIFIERS
        )
        message = str(error.value)
        assert "waiting_at" in message
        assert "test_preferences_driver_native.py" in message
        assert private not in message
    finally:
        steps.close()
