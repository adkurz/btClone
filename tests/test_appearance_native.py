"""Native EN/DE appearance drafts and real startup before window creation."""

import os
import subprocess
import sys
import threading
from unittest.mock import MagicMock

import pytest
import win32con
import wx
from mnemonic_helpers import assert_unique_mnemonics
from native_focus_helpers import focus_state
from native_keyboard_helpers import keyboard_modifiers, post_key
from test_native import app as app
from test_preferences_native import click, modal, persisted
from test_preferences_native import owner as owner

from btclone.domain.models import Appearance, Issue, Language, OperationError

pytestmark = pytest.mark.native


def choose(view, appearance):
    view.appearance.SetSelection(list(Appearance).index(appearance))
    view.appearance.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.EVT_RADIOBOX.typeId, view.appearance.GetId())
    )


@pytest.fixture
def send_key(request):
    """Exercise immediate and delayed native delivery without global input."""
    timers = []

    def send(window, key):
        if request.param:
            timers.append(wx.CallLater(request.param, post_key, window, key))
        else:
            post_key(window, key)

    yield send
    for timer in timers:
        timer.Stop()


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize(
    "send_key", [0, 75], indirect=True, ids=["immediate", "delayed"]
)
def test_appearance_keyboard_apply_cancel_and_reopen(app, owner, monkeypatch, send_key):
    theme = MagicMock()
    monkeypatch.setattr("btclone.ui.theme.apply_to_app", theme)

    def edit():
        view = owner.frame.preferences_window
        view.notebook.SetSelection(view.notebook.FindPage(view.design))
        assert isinstance(view.appearance, wx.RadioBox)
        assert view.appearance.GetLabel() == owner._("Appeara&nce")
        assert [view.appearance.GetString(i) for i in range(3)] == [
            owner._("Use &system setting"),
            owner._("&Light"),
            owner._("&Dark"),
        ]
        assert_unique_mnemonics(
            [
                view.appearance.GetLabel(),
                *(view.appearance.GetString(i) for i in range(3)),
                view.ok.GetLabel(),
                view.cancel.GetLabel(),
                view.apply.GetLabel(),
            ]
        )
        assert view.appearance.GetSelection() == 0 and not view.apply.IsEnabled()
        view.notebook.SetFocus()
        yield lambda: wx.Window.FindFocus() == view.notebook
        with keyboard_modifiers():
            send_key(view.notebook, win32con.VK_TAB)
            # Posting a key is asynchronous. Keep the original ten-second driver
            # deadline, but observe delivery rather than assuming one tick suffices.
            yield lambda: isinstance(wx.Window.FindFocus(), wx.RadioButton)
            focused = wx.Window.FindFocus()
            # wxMSW focuses a native RadioButton; the group handles arrow keys.
            assert isinstance(focused, wx.RadioButton), focus_state(view.appearance)
            assert view.design.IsDescendant(focused)
            assert focused.GetLabel() == owner._("Use &system setting")
            send_key(view.appearance, win32con.VK_DOWN)
            yield lambda: view.appearance.GetSelection() == 1
            assert view.appearance.GetSelection() == 1, (
                wx.Window.FindFocus(),
                view.appearance.GetSelection(),
            )
        assert view.apply.IsEnabled()
        assert owner.service.settings.appearance == Appearance.SYSTEM
        for appearance in (Appearance.LIGHT, Appearance.DARK, Appearance.SYSTEM):
            choose(view, appearance)
            click(view.apply)
            assert view.pending and not view.appearance.IsEnabled()
            yield lambda: not view.pending
            assert view.IsModal() and not view.apply.IsEnabled()
            assert owner.service.settings.appearance == appearance
            assert view.notebook.GetCurrentPage() == view.design
            assert view.appearance_notice.IsShownOnScreen()
            assert (
                owner._(
                    "Preferences saved. Use Exit application, then reopen to apply the language and appearance."
                )
                == view.status.text
            )
        choose(view, Appearance.DARK)
        click(view.apply)
        yield lambda: not view.pending
        choose(view, Appearance.LIGHT)
        click(view.cancel)

    modal(owner, edit())
    assert persisted(owner, app)[0].appearance == Appearance.DARK

    def reopen():
        view = owner.frame.preferences_window
        assert view.appearance.GetSelection() == list(Appearance).index(Appearance.DARK)
        assert not view.apply.IsEnabled()
        view.notebook.SetSelection(view.notebook.FindPage(view.design))
        choose(view, Appearance.LIGHT)
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, reopen())
    assert persisted(owner, app)[0].appearance == Appearance.LIGHT
    theme.assert_not_called()


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_failed_appearance_save_retains_draft_for_retry(app, owner, monkeypatch):
    original_save = owner.service.store.save
    worker_ids, errors = [], []

    def failed_save(settings):
        worker_ids.append(threading.get_ident())
        raise OperationError(Issue.STATE_STORAGE)

    monkeypatch.setattr(owner.service.store, "save", failed_save)
    monkeypatch.setattr(
        "btclone.ui.controller.show_error", lambda *args: errors.append(args)
    )

    def edit():
        view = owner.frame.preferences_window
        view.notebook.SetSelection(view.notebook.FindPage(view.design))
        choose(view, Appearance.DARK)
        click(view.ok)
        yield lambda: not view.pending
        assert view.IsModal() and view.apply.IsEnabled() and view.appearance.IsEnabled()
        assert view.appearance.GetSelection() == list(Appearance).index(Appearance.DARK)
        assert owner.service.settings.appearance == Appearance.SYSTEM
        assert errors and errors[0][0] == view
        assert worker_ids and threading.get_ident() not in worker_ids
        monkeypatch.setattr(owner.service.store, "save", original_save)
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, edit())
    assert persisted(owner, app)[0].appearance == Appearance.DARK


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("appearance", list(Appearance))
def test_real_startup_requests_saved_native_appearance_before_windows(
    workspace, language, appearance
):
    # Each child owns its wx application and a disposable state root. No global
    # Windows appearance setting or production preference is changed.
    code = r"""
import sys
from dataclasses import replace
import wx
import btclone.main as entry
from btclone.domain.models import Appearance
from btclone.infrastructure.settings import SqliteSettings
from pathlib import Path
appearance = Appearance(sys.argv.pop(1))
store = SqliteSettings(Path(sys.argv[sys.argv.index('--state-dir') + 1]))
store.save(replace(store.load(), appearance=appearance))
requests = []
real_apply = entry.theme.apply_to_app
real_frame = entry.MainFrame
class ObservedApp:
    def __init__(self, app):
        self.app = app
    def SetAppearance(self, native):
        assert not wx.GetTopLevelWindows()
        result = self.app.SetAppearance(native)
        assert result == wx.PyApp.AppearanceResult.Ok, result
        requests.append(native)
def apply(app, saved):
    assert saved == appearance
    real_apply(ObservedApp(app), saved)
def frame(*args):
    assert requests == [{
        Appearance.SYSTEM: wx.PyApp.Appearance.System,
        Appearance.LIGHT: wx.PyApp.Appearance.Light,
        Appearance.DARK: wx.PyApp.Appearance.Dark,
    }[appearance]]
    if appearance != Appearance.SYSTEM:
        assert wx.SystemSettings.GetAppearance().IsDark() == (appearance == Appearance.DARK)
    return real_frame(*args)
entry.theme.apply_to_app = apply
entry.MainFrame = frame
assert entry.main() == 0
assert len(requests) == 1
assert not any(name.startswith('keyring') for name in sys.modules)
assert store.load().appearance == appearance
"""
    subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            appearance.value,
            "--state-dir",
            str(workspace),
            "--language",
            language,
            "--smoke-seconds",
            "1",
        ],
        env=dict(os.environ, PATH=""),
        check=True,
        timeout=25,
    )
