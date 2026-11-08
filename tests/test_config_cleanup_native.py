"""Native saved-with-warning delivery, selectable details and undisturbed focus."""

from pathlib import Path

import pytest
import wx
from native_mount_helpers import UI_CASES
from test_crypt_remotes_integration import ready
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigState
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_dialog import saved_cleanup_warning
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("source,mode,language", UI_CASES)
@pytest.mark.parametrize("operation", ["save", "remote", "export"])
def test_native_cleanup_warning_preserves_saved_state_and_focus(
    app, configs, monkeypatch, source, mode, language, operation
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    initial = service.reload()
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    preferences.select(service.executable.path)
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    config = owner.configuration
    errors = []
    owner.error = errors.append
    shown = []
    warning = saved_cleanup_warning(owner._)
    original_modal = wx.Dialog.ShowModal

    def modal(dialog):
        text = next(
            child for child in dialog.GetChildren() if isinstance(child, wx.TextCtrl)
        )
        assert text.GetWindowStyle() & wx.TE_READONLY
        assert warning in text.GetValue()
        assert "freshest-unrelated-token" not in text.GetValue()
        shown.append(dialog.GetTitle())
        wx.CallAfter(dialog.EndModal, wx.ID_OK)
        return original_modal(dialog)

    def fail_cleanup(*args, **kwargs):
        raise OperationError(Issue.CLEANUP)

    frame.Show()
    config.render(initial)
    config.open()
    config.view.active_path.SetFocus()
    app.Yield()
    try:
        monkeypatch.setattr(
            "btclone.application.config_cleanup.dispose_leaf", fail_cleanup
        )
        monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
        if operation == "export":
            monkeypatch.setattr(config, "mode_choice", lambda *args: mode)
            monkeypatch.setattr(config, "plaintext_consent", lambda: True)
            monkeypatch.setattr(
                config, "picker", lambda *args, **kwargs: root / "export.conf"
            )
            config.operations.export()
        elif operation == "remote":
            owner.submit(
                lambda: owner.remotes.service.begin("saved", "local", {}),
                owner.remotes.workflows.completed,
                "configuration",
            )
        else:
            config.operations.save()
        pump(
            app,
            lambda: (
                not owner.busy
                and (
                    bool(shown)
                    if operation == "export"
                    else config.current.cleanup_failed
                )
            ),
            timeout=30,
        )
        assert not errors
        assert config.current.state == ConfigState.READY
        assert service.repository.pending() is None
        assert wx.Window.FindFocus() == config.view.active_path
        if operation == "export":
            assert Path(root / "export.conf").is_file()
            assert config.current == initial
            assert len(shown) == 1
        else:
            assert not shown
            assert config.current.binding == service.repository.active()
            assert warning in config.view.status.text
            assert warning in frame.remotes.status.text
            assert warning in config.view.details_text
            assert not config.view.recovery.IsShown()
            config.operations.review()
            assert len(shown) == 1
            assert wx.Window.FindFocus() == config.view.active_path
        button = config.view.buttons["work_files"]
        assert button.IsEnabled() and button.IsShownOnScreen()
        assert button.GetRect().bottom <= config.view.GetClientSize().height
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
