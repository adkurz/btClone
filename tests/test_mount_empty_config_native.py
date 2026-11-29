"""Native mount creation with a real, newly created rclone configuration."""

import pytest
import wx
from test_native import app as app
from test_native import pump

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Language
from btclone.infrastructure import mount_targets
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.mount_form import MountForm


@pytest.mark.native
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_mount_creation_before_and_after_first_remote(
    app, configs, monkeypatch, source, mode
):
    service, root = configs
    path = None if source == ConfigSourceMode.MANAGED_PRIVATE else root / "fresh.conf"
    if source == ConfigSourceMode.RCLONE_DEFAULT:
        monkeypatch.setenv("RCLONE_CONFIG", str(path))
    password = (
        "Disposable-test-config-password!"
        if mode == ConfigProtectionMode.ENCRYPTED
        else None
    )
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    preferences.select(service.executable.path)
    preferences.desktop(Language.ENGLISH, False, default_mount_parent=str(root))
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = Controller(
        frame,
        preferences,
        logger,
        service.cancel,
        (),
        configurations=service,
        mounts=MountService(service),
    )
    errors = []
    monkeypatch.setattr(
        "btclone.ui.controller.show_error", lambda *args: errors.append(args)
    )
    prompts, forms = [], []
    policy_checks = []

    def folder_mounts_blocked():
        policy_checks.append(wx.IsMainThread())
        return True

    monkeypatch.setattr(mount_targets, "folder_mounts_blocked", folder_mounts_blocked)

    def modal(dialog):
        if isinstance(dialog, MountForm):
            assert dialog.preset.GetSelection() == 0
            dialog.preset.SetSelection(dialog.preset.GetCount() - 1)
            dialog.choose_preset(wx.CommandEvent(wx.EVT_CHOICE.typeId))
            assert dialog.fields["max_age_s"].GetValue() == "3600"
            assert dialog.fields["max_size_mib"].GetValue() == "-1"
            assert dialog.fields["min_free_mib"].GetValue() == "-1"
            assert dialog.fields["buffer_mib"].GetValue() == "16"
            dialog.target_type.SetSelection(2)
            dialog.target_changed()
            assert dialog.folder_policy_notice is not None
            assert dialog.folder_policy_notice.IsShown()
            forms.append(
                (dialog.remote.GetCount(), dialog.fields["parent_folder"].GetValue())
            )
        else:
            prompts.append(
                [
                    child.IsEditable()
                    for child in dialog.GetChildren()
                    if isinstance(child, wx.TextCtrl) and child.GetValue()
                ]
            )
        return wx.ID_CANCEL

    monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
    owner.mounts.next_poll = float("inf")
    frame.Show()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    app.Yield()
    add_mount = frame.actions["mount_create"]

    def request_mount():
        assert frame.GetMenuBar().IsEnabled(add_mount)
        assert frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, add_mount))

    try:
        owner.submit(
            lambda: ConfigTransactions(service).create(
                path, source, mode, password, root
            ),
            owner.configuration.render,
            "configuration",
        )
        pump(app, lambda: not owner.busy, timeout=20)
        assert not errors
        owner.mounts.reload()
        pump(
            app,
            lambda: bool(errors) or (owner.mounts.loaded and not owner.busy),
            timeout=20,
        )
        assert not errors
        created = owner.configuration.current
        assert created.state == ConfigState.READY and created.remote_rows == ()
        frame.mounts.table.SetFocus()
        request_mount()
        pump(app, lambda: bool(prompts or errors))
        assert not errors and not forms and not policy_checks
        assert prompts == [[False]]
        assert owner.configuration.current == created
        assert frame.remotes.buttons["create"].IsEnabled()
        assert wx.Window.FindFocus() == frame.mounts.table

        owner.submit(
            lambda: owner.remotes.service.begin("disk", "local", {}),
            owner.remotes.workflows.completed,
            "configuration",
        )
        pump(
            app,
            lambda: bool(errors) or (bool(frame.remotes.rows) and not owner.busy),
            timeout=20,
        )
        assert not errors
        assert (
            owner.configuration.current.binding.config_id == created.binding.config_id
        )
        request_mount()
        pump(app, lambda: bool(forms or errors))
        assert not errors and forms == [(1, str(root))]
        assert policy_checks == [False]
        assert prompts == [[False]]
    finally:
        owner._dispose()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
