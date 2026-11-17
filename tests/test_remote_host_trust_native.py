"""Real native trust review through menus and the failed-test result action."""

import threading
from pathlib import Path

import pytest
import wx
from native_context_helpers import context_command
from native_label_helpers import assert_native_label
from native_mount_helpers import UI_CASES
from remote_servers import sftp
from test_crypt_remotes_integration import ready, selected
from test_native import app as app
from test_native import pump

from btclone.application.remote_testing import test_connection as connection
from btclone.application.services import PreferencesService
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.remote_trust import HostKeyDialog


@pytest.mark.native
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_native_permanent_trust_requires_consent_and_preserves_cancelled_config(
    app, configs, monkeypatch, source, mode, language
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    authenticated = threading.Event()
    with sftp(root, authenticated=authenticated) as (fields, known):
        known.write_text("", encoding="ascii")
        remotes.begin("ssh", "sftp", fields)
        preferences = PreferencesService(
            SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
        )
        preferences.select(service.executable.path)
        frame = MainFrame(Translation(language), language)
        logger = activity_logger(root / "state")
        owner = Controller(
            frame, preferences, logger, service.cancel, (), configurations=service
        )
        errors, reviews, saved = [], [], []
        owner.error = errors.append
        frame.Show()
        frame.notebook.SetSelection(0)
        original = Path(service.verified_active().path)
        before = original.read_bytes()
        response = [wx.ID_CANCEL]
        original_modal = HostKeyDialog.ShowModal

        def choose(dialog):
            assert (
                isinstance(dialog.details, wx.TextCtrl)
                and not dialog.details.IsEditable()
            )
            assert_native_label(dialog.details)
            assert not dialog.save.IsEnabled() and not dialog.consent.GetValue()
            assert dialog.GetDefaultItem().GetId() == wx.ID_CANCEL
            assert not authenticated.is_set()
            reviews.append(dialog.details.GetValue())
            if response[0] == wx.ID_OK:
                dialog.consent.SetValue(True)
                dialog.consent.GetEventHandler().ProcessEvent(
                    wx.CommandEvent(wx.EVT_CHECKBOX.typeId, dialog.consent.GetId())
                )
                assert dialog.save.IsEnabled()
            wx.CallAfter(dialog.EndModal, response[0])
            return original_modal(dialog)

        monkeypatch.setattr(HostKeyDialog, "ShowModal", choose)
        monkeypatch.setattr(
            "btclone.ui.remote_trust.show_details", lambda *args: saved.append(args)
        )
        try:
            owner.configuration.render(service.reload())
            pump(app, lambda: not owner.busy, timeout=45)
            frame.remotes.table.Select(
                next(i for i, r in enumerate(frame.remotes.rows) if r.name == "ssh")
            )
            owner.remotes.enable()
            assert owner.remotes.allowed("remote_trust")
            context_command(
                monkeypatch, frame.remotes.table, owner.remotes.captions["remote_trust"]
            )
            pump(app, lambda: len(reviews) == 1 and not owner.busy, timeout=45)
            assert original.read_bytes() == before and not saved
            assert wx.Window.FindFocus() == frame.remotes.table
            response[0] = wx.ID_OK
            result = connection(remotes, selected(remotes, "ssh"))
            assert result.state == ConnectionState.TRUST
            monkeypatch.setattr(
                "btclone.ui.remote_controller.show_details",
                lambda *args, **kwargs: bool(kwargs.get("action")),
            )
            owner.remotes.tested(result)
            pump(app, lambda: bool(saved) and not owner.busy, timeout=60)
            assert len(reviews) == 2 and not errors
            assert "host_keys" in service.definitions(service.verified_active())["ssh"]
            assert wx.Window.FindFocus() == frame.remotes.table
        finally:
            owner.timer.Stop()
            owner.executor.shutdown(wait=True)
            frame.Destroy()
            app.Yield()
            for handler in logger.handlers:
                handler.close()
