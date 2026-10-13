"""Native completion dialogs and revision-bound result columns in both languages."""

import threading
from dataclasses import replace
from uuid import uuid4

import pytest
import wx

from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.models import Language
from rclone_manager.domain.remotes import ConnectionResult, ConnectionState, Remote
from rclone_manager.infrastructure.activity import activity_logger
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.localization import Translation
from rclone_manager.infrastructure.settings import SqliteSettings
from rclone_manager.ui.controller import Controller
from rclone_manager.ui.frame import MainFrame
from rclone_manager.ui.remote_text import connection_text


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize(
    ("state", "english", "german"),
    [
        (ConnectionState.SUCCESS, "Successful", "Erfolgreich"),
        (
            ConnectionState.AUTHENTICATION,
            "Failed: authentication/access",
            "Fehlgeschlagen: Anmeldung/Zugriff",
        ),
        (
            ConnectionState.TRUST,
            "Failed: server identity",
            "Fehlgeschlagen: Serveridentität",
        ),
        (ConnectionState.UNSUPPORTED, "Unsupported", "Nicht unterstützt"),
        (ConnectionState.NETWORK, "Failed: network", "Fehlgeschlagen: Netzwerk"),
        (ConnectionState.PATH, "Failed: directory", "Fehlgeschlagen: Verzeichnis"),
        (ConnectionState.FAILED, "Failed", "Fehlgeschlagen"),
    ],
)
def test_result_dialog_and_column(
    app, configs, monkeypatch, language, state, english, german
):
    service, root = configs
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    panel = frame.remotes
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "fixture-ä", "local")
    result = ConnectionResult(remote, state, "2026-10-13T12:00:00+00:00")
    expected = german if language == Language.GERMAN else english
    dialogs = []
    gui_thread = threading.get_ident()

    def modal(dialog):
        assert threading.get_ident() == gui_thread
        # The list is updated before the automatically opened result dialog.
        assert panel.table.GetItemText(0, 2) == expected
        children = list(dialog.GetChildren())
        text = next(child for child in children if isinstance(child, wx.TextCtrl))
        assert text.GetWindowStyle() & wx.TE_READONLY
        assert text.GetWindowStyle() & wx.TE_MULTILINE
        assert children[children.index(text) - 1].GetLabel() == dialog.GetTitle()
        assert dialog.GetTitle() == (
            "Ergebnis des Verbindungstests"
            if language == Language.GERMAN
            else "Connection test result"
        )
        assert remote.name in text.GetValue()
        assert expected in text.GetValue()
        assert connection_text(state, owner._) in text.GetValue()
        dialogs.append(dialog.GetTitle())
        return wx.ID_OK

    monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
    frame.Show()
    try:
        panel.render((remote,))
        panel.table.Select(0)
        panel.table.SetFocus()
        app.Yield()
        owner.remotes.tested(result)
        app.Yield()
        assert len(dialogs) == 1
        assert panel.selected() == remote
        assert wx.Window.FindFocus() == panel.table
        assert panel.status.text == connection_text(state, owner._)
        untested = owner._("Not tested for this configuration revision")
        for changed in (
            replace(remote, revision="b" * 64),
            replace(remote, config_id=str(uuid4())),
            replace(remote, remote_id=str(uuid4())),
        ):
            panel.render((changed,))
            assert panel.table.GetItemText(0, 2) == untested
        panel.render((remote,))
        assert panel.table.GetItemText(0, 2) == expected
        assert len(dialogs) == 1  # Rendering/reload never repeats the dialog.
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
