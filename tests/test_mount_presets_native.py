"""Native preset transitions and durable profile readback, using disposable state."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from uuid import uuid4

import pytest
import wx

from btclone.domain.models import Language
from btclone.domain.mounts import PRESETS, CacheMode, MountProfile, VfsSettings
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_store import MountStore
from btclone.ui.mount_form import MountForm

pytestmark = pytest.mark.native
CUSTOM = VfsSettings(
    cache_mode=CacheMode.FULL,
    read_only=True,
    max_size_mib=321,
    max_age_s=987,
    min_free_mib=12,
    cache_poll_s=7,
    write_back_s=19,
    dir_cache_s=67,
    poll_s=23,
    buffer_mib=13,
    read_ahead_mib=31,
)


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


def assert_settings(form, settings):
    assert form.cache_mode.GetSelection() == list(CacheMode).index(settings.cache_mode)
    assert form.read_only.GetValue() == settings.read_only
    for key, value in asdict(settings).items():
        if key in form.fields:
            assert form.fields[key].GetValue() == str(value), key


def choose(form, control, selection, event_type):
    control.SetSelection(selection)
    event = wx.CommandEvent(event_type, control.GetId())
    event.SetEventObject(control)
    control.GetEventHandler().ProcessEvent(event)


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("initial", [*PRESETS.values(), CUSTOM, VfsSettings()])
def test_preset_switch_save_restart_and_reopen(app, workspace, language, initial):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "fixture",
        vfs=initial,
        automatic_recovery=True,
    )
    translation = Translation(language)
    with ThreadPoolExecutor(max_workers=1) as worker:
        store = worker.submit(MountStore, workspace).result()
        worker.submit(store.save, profile).result()
        (profile,) = worker.submit(store.profiles).result()
        # Exercise every directed preset-to-preset transition as well as custom.
        for index in (0, 1, 2, 0, 2, 1):
            settings = tuple(PRESETS.values())[index]
            form = MountForm(None, translation, (remote,), profile)
            try:
                assert_settings(form, profile.vfs)
                assert form.automatic_recovery.GetValue()
                expected = next(
                    (i for i, v in enumerate(PRESETS.values()) if v == profile.vfs), 3
                )
                assert form.preset.GetSelection() == expected
                form.Show()
                app.Yield()
                form.preset.SetFocus()
                choose(form, form.preset, index, wx.wxEVT_CHOICE)
                app.Yield()
                assert_settings(form, settings)
                assert form.preset.GetSelection() == index
                assert wx.Window.FindFocus() == form.preset
                wx.CallAfter(form.save, wx.CommandEvent())
                assert form.ShowModal() == wx.ID_OK
                assert form.result == replace(profile, vfs=settings)
                worker.submit(store.save, form.result).result()
            finally:
                form.Destroy()
                app.Yield()
            store = worker.submit(MountStore, workspace).result()
            (profile,) = worker.submit(store.profiles).result()
            assert profile.vfs == settings
            assert profile.vfs.arguments() == settings.arguments()
            reopened = MountForm(None, translation, (remote,), profile)
            try:
                assert reopened.preset.GetSelection() == index
                assert_settings(reopened, settings)
                assert reopened.automatic_recovery.GetValue()
            finally:
                reopened.Destroy()
                app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("field", list(asdict(VfsSettings())))
def test_manual_vfs_edits_mark_custom_and_presets_replace_every_field(
    app, language, field
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    form = MountForm(None, Translation(language), (remote,), selected=remote)
    try:
        assert form.preset.GetSelection() == 1
        assert form.cache_mode.GetSelection() == list(CacheMode).index(CacheMode.FULL)
        args = PRESETS["general"].arguments()
        assert args[args.index("--vfs-cache-mode") + 1] == "full"
        if field == "cache_mode":
            choose(
                form,
                form.cache_mode,
                list(CacheMode).index(CacheMode.WRITES),
                wx.wxEVT_CHOICE,
            )
        elif field == "read_only":
            form.read_only.SetValue(True)
            event = wx.CommandEvent(wx.wxEVT_CHECKBOX, form.read_only.GetId())
            form.read_only.GetEventHandler().ProcessEvent(event)
        else:
            form.fields[field].SetValue("invalid")
        assert form.preset.GetSelection() == 3
        choose(form, form.preset, 0, wx.wxEVT_CHOICE)
        assert form.preset.GetSelection() == 0
        assert_settings(form, PRESETS["conservative"])
        # Custom is a marker: selecting it must not replace any values.
        choose(form, form.preset, 3, wx.wxEVT_CHOICE)
        assert_settings(form, PRESETS["conservative"])
        choose(form, form.preset, wx.NOT_FOUND, wx.wxEVT_CHOICE)
        assert_settings(form, PRESETS["conservative"])
    finally:
        form.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("settings", [CUSTOM, VfsSettings()])
def test_custom_profile_save_and_invalid_edit_cancel(
    app, workspace, monkeypatch, language, settings
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    profile = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "fixture", vfs=settings
    )
    translation = Translation(language)
    with ThreadPoolExecutor(max_workers=1) as worker:
        store = worker.submit(MountStore, workspace).result()
        worker.submit(store.save, profile).result()
        form = MountForm(None, translation, (remote,), profile)
        try:
            assert form.preset.GetSelection() == 3
            assert_settings(form, settings)
            wx.CallAfter(form.save, wx.CommandEvent())
            assert form.ShowModal() == wx.ID_OK
            assert form.result == profile
            worker.submit(store.save, form.result).result()
        finally:
            form.Destroy()
            app.Yield()
        store = worker.submit(MountStore, workspace).result()
        (saved,) = worker.submit(store.profiles).result()
        assert saved == profile
        form = MountForm(None, translation, (remote,), saved)
        errors = []
        monkeypatch.setattr(
            "btclone.ui.mount_form.show_error", lambda *args: errors.append(args)
        )
        try:
            assert form.preset.GetSelection() == 3
            assert_settings(form, settings)
            choose(form, form.preset, 1, wx.wxEVT_CHOICE)
            form.fields["cache_poll_s"].SetValue("0")
            form.save(wx.CommandEvent())
            assert form.result is None and len(errors) == 1
            assert form.preset.GetSelection() == 3
            wx.CallAfter(form.EndModal, wx.ID_CANCEL)
            assert form.ShowModal() == wx.ID_CANCEL
            assert worker.submit(store.profiles).result() == (profile,)
        finally:
            form.Destroy()
            app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("enabled", [False, True])
def test_recovery_checkbox_cancel_save_and_reopen(app, workspace, language, enabled):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "fixture",
        automatic_recovery=enabled,
    )
    translation = Translation(language)
    with ThreadPoolExecutor(max_workers=1) as worker:
        store = worker.submit(MountStore, workspace).result()
        worker.submit(store.save, profile).result()
        for save in (False, True):
            form = MountForm(None, translation, (remote,), profile)
            try:
                assert form.automatic_recovery.GetValue() == enabled
                assert form.automatic_recovery.GetLabel() == translation.gettext(
                    "Automatic reco&very"
                )
                form.automatic_recovery.SetValue(not enabled)
                if save:
                    wx.CallAfter(form.save, wx.CommandEvent())
                    assert form.ShowModal() == wx.ID_OK
                    assert form.result == replace(
                        profile, automatic_recovery=not enabled
                    )
                    worker.submit(store.save, form.result).result()
                else:
                    wx.CallAfter(form.EndModal, wx.ID_CANCEL)
                    assert form.ShowModal() == wx.ID_CANCEL
                    assert form.result is None
            finally:
                form.Destroy()
                app.Yield()
            reopened = worker.submit(MountStore, workspace).result()
            expected = (
                replace(profile, automatic_recovery=not enabled) if save else profile
            )
            assert worker.submit(reopened.profiles).result() == (expected,)
        form = MountForm(None, translation, (remote,), expected)
        try:
            assert form.automatic_recovery.GetValue() != enabled
        finally:
            form.Destroy()
            app.Yield()
