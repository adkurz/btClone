"""Real owned-process failure, durable background delivery and native focus."""

import threading
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from test_native import pump
from test_phase5_remotes import ready

from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.infrastructure.activity import activity_logger, history
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import activity_text, issue_text


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("log_failure", [False, True])
def test_background_faults_persist_once_without_focus_or_recovery_loss(
    configs, monkeypatch, language, mode, log_failure
):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("disk", "local", {})
    remote = next(item for item in remotes.list() if item.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "private-profile-canary",
        str(backend),
        str(root / "mounted"),
    )
    mounts.save(profile)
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
    errors = []
    owner.error = errors.append
    ui = owner.mounts
    ui.next_poll = float("inf")
    frame.Show()
    app.Yield()
    worker_ids = []
    real_info = logger.info

    def logged(*args):
        worker_ids.append(threading.get_ident())
        real_info(*args)

    monkeypatch.setattr(logger, "info", logged)

    def poll():
        ui.next_poll = 0
        ui.poll()
        assert owner.busy
        ui.next_poll = float("inf")
        pump(app, lambda: not owner.busy)
        assert wx.Window.FindFocus() == frame.activity_text, focus_state(
            frame.activity_text
        )

    def activities():
        return tuple(
            event
            for event in owner.events
            if event.code in {"mount_attention", "mount_restored"}
        )

    try:
        owner.start()
        pump(app, lambda: not owner.busy and owner.remotes.ready)
        ui.reload()
        pump(app, lambda: not owner.busy and bool(frame.mounts.rows))
        frame.mounts.table.Select(0)
        ui.start()
        pump(app, lambda: not owner.busy and mounts.active())
        process = mounts.processes[profile.profile_id]
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        # SetFocus must target the realized page, not a pending notebook switch.
        app.Yield()
        frame.activity_text.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == frame.activity_text, focus_state(
            frame.activity_text
        )
        poll()
        assert not activities()
        real_call = process.call

        def failed_call(*args, **kwargs):
            raise OperationError(Issue.RC)

        monkeypatch.setattr(process, "call", failed_call)
        poll()
        assert (
            frame.mounts.observations[profile.profile_id].state == MountState.DEGRADED
        )
        assert [item.issue for item in activities()] == [Issue.RC]
        text = frame.activity_text.GetValue()
        assert issue_text(Issue.RC, owner._) in text
        assert activity_text("mount_attention", owner._) in text
        frame.activity_text.SetSelection(0, 5)
        unchanged = MagicMock(wraps=frame.activity_text.ChangeValue)
        monkeypatch.setattr(frame.activity_text, "ChangeValue", unchanged)
        poll()
        assert frame.activity_text.GetSelection() == (0, 5)
        unchanged.assert_not_called()
        assert frame.activity_text.GetValue() == text
        monkeypatch.setattr(process, "call", real_call)
        poll()
        assert [item.code for item in activities()] == [
            "mount_attention",
            "mount_restored",
        ], frame.mounts.observations[profile.profile_id]
        poll()
        assert len(activities()) == 2
        previous = mounts.store.previous(profile.profile_id)
        assert previous and process.cache.is_dir()
        process.process.kill()
        process.process.wait(timeout=3)
        if log_failure:

            def unavailable(*args):
                raise OSError("secret-output-canary")

            monkeypatch.setattr(logger, "info", unavailable)
        poll()
        assert not mounts.active()
        assert (
            frame.mounts.observations[profile.profile_id].state
            == MountState.NEEDS_ACTION
        )
        assert mounts.store.previous(profile.profile_id) == previous
        assert process.cache.is_dir()
        if log_failure:
            assert len(activities()) == 2 and ui.activity.pending
            assert frame.mounts.status.text == issue_text(
                Issue.ACTIVITY_STORAGE, owner._
            )
            monkeypatch.setattr(logger, "info", logged)
            # No live process remains: the pending durable event must still retry.
            poll()
            assert not ui.activity.pending and not frame.mounts.status.text
        assert [item.issue for item in activities()] == [
            Issue.RC,
            Issue.NONE,
            Issue.MOUNT_RECOVERY,
        ]
        ui.loaded = False
        poll()
        assert len(activities()) == 3
        assert (
            frame.mounts.observations[profile.profile_id].state
            == MountState.NEEDS_ACTION
        )
        assert mounts.store.previous(profile.profile_id) == previous
        assert tuple(owner.events) == history(root / "state")
        content = (root / "state" / "activity.jsonl").read_text(encoding="utf-8")
        for secret in (
            "private-profile-canary",
            "secret-output-canary",
            "Disposable-config-unlock",
        ):
            assert (
                secret not in content and secret not in frame.activity_text.GetValue()
            )
        assert worker_ids and threading.get_ident() not in worker_ids
        assert not errors
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in logger.handlers:
            handler.close()
