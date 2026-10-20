"""Native startup ordering and explicit resume/cancellation in both languages."""

from types import SimpleNamespace

import pytest
import wx
from native_focus_helpers import focus_state
from test_mount_restart import reconstructed
from test_native import pump
from test_phase5_remotes import ready

from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, Language
from btclone.domain.mounts import MountProfile
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_native_saved_profile_startup_and_interrupted_resume(
    configs, monkeypatch, language, mode
):
    from uuid import uuid4

    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    original = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Saved profile",
        str(backend),
        str(root / "mounted"),
    )
    original.save(profile)
    assert original.start(profile.profile_id).ready
    original.stop(profile.profile_id, force=True)
    command(
        config.context(config.repository.active()),
        ("config", "update", "disk", "description", "refreshed fixture"),
        config.cancel,
    )
    restarted_config = reconstructed(config)
    mounts = MountService(restarted_config)
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(restarted_config.cancel)
    )
    preferences.select(config.executable.path)
    logger = activity_logger(root / "state")
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame,
        preferences,
        logger,
        restarted_config.cancel,
        (),
        configurations=restarted_config,
        mounts=mounts,
    )
    errors, confirmations = [], []
    owner.error = errors.append
    accepted = False

    def confirm(parent, message, title, style):
        confirmations.append((title, message))
        assert profile.name in message and remote.name in message
        assert "Disposable-config-unlock" not in message
        assert style & wx.NO_DEFAULT
        return SimpleNamespace(
            ShowModal=lambda: wx.ID_YES if accepted else wx.ID_NO,
            Destroy=lambda: None,
        )

    # Keep the real confirmation helper/signature; only automate the native
    # MessageDialog response, without relying on EndModal for Windows TaskDialog.
    monkeypatch.setattr(wx, "MessageDialog", confirm)
    frame.Show()
    app.Yield()
    ui = owner.mounts
    ui.next_poll = float("inf")
    try:
        # Force the ordering that previously left a stale unavailable name.
        ui.render((mounts.profiles(), mounts.inspect_all()))
        assert frame.mounts.table.GetItemText(0, 1) == owner._(
            "Unavailable in active configuration"
        )
        frame.mounts.table.Select(0)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
        app.Yield()
        frame.mounts.table.SetFocus()
        owner.start()
        pump(
            app,
            lambda: (
                not owner.busy
                and owner.configuration.current.state == ConfigState.CHANGED
            ),
        )
        # Establish the action's initial focus after startup has delivered all
        # native page/selection messages. Final assertions never reassign it.
        app.Yield()
        frame.mounts.table.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == frame.mounts.table, focus_state(
            frame.mounts.table
        )
        assert frame.GetMenuBar().IsEnabled(frame.actions["mount_start"])
        assert not frame.GetMenuBar().IsEnabled(frame.actions["mount_delete"])
        retained = mounts.store.previous(profile.profile_id)
        ui.start()
        pump(app, lambda: not owner.busy and bool(confirmations))
        assert frame.mounts.table.GetItemText(0, 1) == "disk"
        assert wx.Window.FindFocus() == frame.mounts.table, focus_state(
            frame.mounts.table
        )
        assert (
            not mounts.active()
            and mounts.store.previous(profile.profile_id) == retained
        )
        assert (
            frame.mounts.observations[profile.profile_id].issue == Issue.MOUNT_RECOVERY
        )
        accepted = True
        ui.start()
        pump(
            app,
            lambda: (
                not owner.busy and frame.mounts.observations[profile.profile_id].ready
            ),
        )
        assert len(confirmations) == 2 and not errors
        assert frame.mounts.table.GetItemText(0, 1) == "disk"
        assert wx.Window.FindFocus() == frame.mounts.table, focus_state(
            frame.mounts.table
        )
        stopped = []
        owner.submit(
            lambda: mounts.stop(profile.profile_id, writers_closed=True),
            stopped.append,
            "mount",
        )
        pump(app, lambda: not owner.busy)
        assert len(stopped) == 1 and not errors
        assert mounts.store.uncertain() == ()
        # A configuration result delivered before the first mount poll must
        # not suppress loading profiles from disk.
        ui.loaded = False
        ui.render_current()
        assert not ui.loaded
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in logger.handlers:
            handler.close()
