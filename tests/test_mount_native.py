"""Real native profiles, background delivery, focus and shutdown consent paths."""

from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest
import wx
from test_native import pump
from test_phase5_remotes import ready

from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.mounts import MountMode
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_dialog import confirmation
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.mount_form import MountForm


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_native_mount_profile_worker_and_exit(configs, monkeypatch, language, mode):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "content"
    backend.mkdir()
    mounts = MountService(config)
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(config.cancel)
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
        config.cancel,
        (),
        configurations=config,
        mounts=mounts,
    )
    errors, details = [], []
    owner.error = errors.append
    monkeypatch.setattr(
        "btclone.ui.mount_controller.show_details",
        lambda *args: details.append(args[-1]),
    )
    confirmed = []

    def consent(*args):
        confirmed.append(args[1])
        return True

    monkeypatch.setattr(
        "btclone.ui.mount_controller.confirmation",
        create_autospec(confirmation, side_effect=consent),
    )
    frame.Show()
    app.Yield()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    ui = owner.mounts
    ui.next_poll = float("inf")
    owner.start()
    pump(app, lambda: not owner.busy and owner.remotes.ready)
    form = MountForm(frame, frame.translation, (remote,), selected=remote)
    try:
        body = form.fields["name"].GetParent()
        children = list(body.GetChildren())
        for control in (
            *form.fields.values(),
            form.remote,
            form.target_type,
            form.mode,
            form.preset,
            form.cache_mode,
        ):
            label = children[children.index(control) - 1]
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        form.target_type.SetSelection(2)
        form.target_changed()
        assert form.mode.GetSelection() == 0 and not form.mode.IsEnabled()
        form.target_type.SetSelection(1)
        form.target_changed()
        assert form.mode.IsEnabled()
        form.preset.SetSelection(2)
        form.choose_preset(wx.CommandEvent())
        assert (
            form.read_only.GetValue() and form.cache_mode.GetStringSelection() == "off"
        )
        form.preset.SetSelection(1)
        form.choose_preset(wx.CommandEvent())
        form.fields["name"].ChangeValue("native fixture")
        form.fields["subpath"].ChangeValue(str(backend))
        form.fields["target"].ChangeValue(str(root / "mounted"))
        form.target_type.SetSelection(2)
        form.target_changed()
        modal_result = []
        monkeypatch.setattr(form, "EndModal", modal_result.append)
        form.save(wx.CommandEvent())
        assert modal_result == [wx.ID_OK] and form.result.mode == MountMode.FIXED
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
        frame.remotes.table.SetFocus()
        original_modal = MountForm.ShowModal

        def create_modal(dialog):
            dialog.fields["name"].ChangeValue("native fixture")
            dialog.fields["subpath"].ChangeValue(str(backend))
            dialog.fields["target"].ChangeValue(str(root / "mounted"))
            dialog.target_type.SetSelection(2)
            dialog.target_changed()
            wx.CallAfter(dialog.save, wx.CommandEvent())
            return original_modal(dialog)

        monkeypatch.setattr(MountForm, "ShowModal", create_modal)
        ui.create()
        pump(app, lambda: not owner.busy and len(frame.mounts.rows) == 1)
        item = frame.mounts.rows[0]
        assert frame.notebook.GetCurrentPage() == frame.mounts
        frame.mounts.table.Select(0)
        frame.mounts.table.SetFocus()
        ui.enable()
        ui.start()
        assert frame.mounts.buttons["cancel"].IsEnabled()
        pump(
            app,
            lambda: not owner.busy and frame.mounts.observations[item.profile_id].ready,
        )
        assert not errors
        assert wx.Window.FindFocus() == frame.mounts.table
        ui.details()
        assert details and item.config_id in details[-1]
        assert "Disposable-config-unlock" not in details[-1]
        assert str(mounts.processes[item.profile_id].cache) in details[-1]
        owner.help(wx.CommandEvent())
        assert ("Strg+M" if language == Language.GERMAN else "Ctrl+M") in details[-1]
        skipped = []
        ui.key(
            SimpleNamespace(
                GetKeyCode=lambda: wx.WXK_DELETE, Skip=lambda: skipped.append(True)
            )
        )
        assert skipped and not confirmed and mounts.active()
        context_items = []
        monkeypatch.setattr(
            frame.mounts.table,
            "PopupMenu",
            lambda menu: context_items.extend(
                item.GetId() for item in menu.GetMenuItems()
            ),
        )
        ui.context(wx.ContextMenuEvent())
        assert set(context_items) == {
            frame.actions["mount_" + key] for key in frame.mount_captions
        }
        assert wx.Window.FindFocus() == frame.mounts.table
        # Closing must ask, keep the UI alive during the worker, then exit only
        # after actual process/filesystem disappearance.
        assert not ui.request_exit()
        assert frame.IsShown() and owner.busy
        pump(app, lambda: owner.closing)
        assert not mounts.active()
        assert confirmed and not errors
    finally:
        if form:
            form.Destroy()
        if mounts.active():
            mounts.stop(next(iter(mounts.processes)), force=True)
        if not owner.closing:
            owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in logger.handlers:
            handler.close()
