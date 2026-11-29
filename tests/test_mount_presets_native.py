"""Native preset transitions and durable profile readback, using disposable state."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from uuid import uuid4

import pytest
import wx

from btclone.domain.models import Language
from btclone.domain.mounts import (
    PRESETS,
    CacheMode,
    MountProfile,
    VfsDefaults,
    VfsSettings,
)
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_store import MountStore
from btclone.ui.mount_form import MountForm

pytestmark = pytest.mark.native
DEFAULTS = VfsDefaults(
    CacheMode.OFF,
    {
        "max_size_mib": -1,
        "max_age_s": 3600,
        "min_free_mib": -1,
        "cache_poll_s": 60,
        "write_back_s": 5,
        "dir_cache_s": 300,
        "poll_s": 60,
        "buffer_mib": 16,
        "read_ahead_mib": 0,
    },
)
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
    assert form.cache_mode.GetSelection() == [*CacheMode, None].index(
        settings.cache_mode
    )
    assert form.read_only.GetValue() == settings.read_only
    for key, value in asdict(settings).items():
        if key not in DEFAULTS.numeric:
            continue
        effective = DEFAULTS.numeric[key] if value is None else value
        assert form.fields[key].GetValue() == str(effective), key


def choose(form, control, selection, event_type):
    control.SetSelection(selection)
    event = wx.CommandEvent(event_type, control.GetId())
    event.SetEventObject(control)
    control.GetEventHandler().ProcessEvent(event)


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "initial", [*PRESETS.values(), CUSTOM, VfsSettings(), VfsSettings(CacheMode.FULL)]
)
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
        choices = (*PRESETS.values(), None, VfsSettings())
        for index in (0, 1, 2, 0, 2, 1, 4, 0):
            settings = choices[index]
            form = MountForm(
                None, translation, (remote,), profile, vfs_defaults=DEFAULTS
            )
            try:
                assert_settings(form, profile.vfs)
                assert form.automatic_recovery.GetValue()
                expected = next(
                    (i for i, v in enumerate(choices) if v == profile.vfs), 3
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
            reopened = MountForm(
                None, translation, (remote,), profile, vfs_defaults=DEFAULTS
            )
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
    form = MountForm(
        None, Translation(language), (remote,), selected=remote, vfs_defaults=DEFAULTS
    )
    try:
        assert_settings(form, PRESETS["general"])
        assert form.preset.GetSelection() == list(PRESETS).index("general")
        choose(form, form.preset, len(PRESETS) + 1, wx.wxEVT_CHOICE)
        assert_settings(form, VfsSettings())
        assert "Off" in form.cache_mode.GetStringSelection()
        if field == "cache_mode":
            choose(
                form,
                form.cache_mode,
                list(CacheMode).index(CacheMode.MINIMAL),
                wx.wxEVT_CHOICE,
            )
            assert_settings(form, VfsSettings(cache_mode=CacheMode.MINIMAL))
        elif field == "read_only":
            form.read_only.SetValue(True)
            event = wx.CommandEvent(wx.wxEVT_CHECKBOX, form.read_only.GetId())
            form.read_only.GetEventHandler().ProcessEvent(event)
        else:
            form.fields[field].SetValue("invalid")
        assert form.preset.GetSelection() == 3
        choose(form, form.preset, 1, wx.wxEVT_CHOICE)
        assert form.preset.GetSelection() == 1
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
        form = MountForm(None, translation, (remote,), profile, vfs_defaults=DEFAULTS)
        try:
            assert form.preset.GetSelection() == (3 if settings == CUSTOM else 4)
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
        form = MountForm(None, translation, (remote,), saved, vfs_defaults=DEFAULTS)
        errors = []
        monkeypatch.setattr(
            "btclone.ui.mount_form.show_error", lambda *args: errors.append(args)
        )
        try:
            assert form.preset.GetSelection() == (3 if settings == CUSTOM else 4)
            assert_settings(form, settings)
            choose(form, form.preset, 1, wx.wxEVT_CHOICE)
            form.fields["cache_poll_s"].SetValue("-1")
            form.save(wx.CommandEvent())
            assert form.result is None and len(errors) == 1
            assert form.preset.GetSelection() == 3
            wx.CallAfter(form.EndModal, wx.ID_CANCEL)
            assert form.ShowModal() == wx.ID_CANCEL
            assert worker.submit(store.profiles).result() == (profile,)
        finally:
            form.Destroy()
            app.Yield()


@pytest.mark.parametrize(
    "defaults", [replace(DEFAULTS, cache_mode=CacheMode.WRITES), None]
)
@pytest.mark.parametrize("size_override", ["0", "-1", ""])
def test_clear_cache_setting_restores_default_and_preserves_other_edits(
    app, defaults, size_override
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "disk", "local")
    profile = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "fixture", vfs=CUSTOM
    )
    form = MountForm(
        None, Translation(Language.ENGLISH), (remote,), profile, vfs_defaults=defaults
    )
    try:
        choose(form, form.preset, len(PRESETS), wx.wxEVT_CHOICE)
        cache_label = (
            form.cache_mode.GetString(list(CacheMode).index(defaults.cache_mode))
            if defaults
            else Translation(Language.ENGLISH).gettext("Unknown")
        )
        assert cache_label in form.preset.GetString(len(PRESETS) + 1)
        assert cache_label in form.cache_mode.GetString(len(CacheMode))
        form.Show()
        app.Yield()
        age = form.fields["max_age_s"]
        age.SetFocus()
        age.SetValue("")
        for key in ("max_size_mib", "min_free_mib"):
            field = form.fields[key]
            field.SetFocus()
            field.SetValue("")
            age.SetFocus()
            assert field.GetValue() == ("-1" if defaults else "")
            if size_override:
                field.SetFocus()
                field.SetValue("")
                field.SetValue(size_override)
        assert age.GetValue() == ("3600" if defaults else "")
        wx.CallAfter(form.save, wx.CommandEvent())
        assert form.ShowModal() == wx.ID_OK
        size = int(size_override) if size_override else None
        assert form.result.vfs == replace(
            CUSTOM, max_age_s=None, max_size_mib=size, min_free_mib=size
        )
        assert "--vfs-cache-max-age" not in form.result.vfs.arguments()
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
