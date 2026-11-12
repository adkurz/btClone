"""Real owned-process failure, durable background delivery and native focus."""

import threading
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from test_crypt_remotes_integration import ready
from test_native import pump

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
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("logging_state", ["normal", "failure", "stalled"])
def test_background_faults_persist_once_without_focus_or_recovery_loss(
    configs, monkeypatch, language, mode, logging_state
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
        # Activity behavior does not depend on folder junction support.
        "auto",
    )
    mounts.save(profile)
    store = SqliteSettings(root / "state")
    store.save(replace(store.load(), toggle_window_hotkey="CTRL+SHIFT+ALT+F23"))
    preferences = PreferencesService(store, WindowsDependencies(config.cancel))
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
    tray = owner.desktop.tray
    assert tray.installed
    balloon = MagicMock()
    monkeypatch.setattr(tray, "ShowBalloon", balloon)
    real_info = logger.info
    entered, release = threading.Event(), threading.Event()
    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    notification_clock = [0.0]
    monkeypatch.setattr(
        "btclone.ui.mount_notifications.monotonic", lambda: notification_clock[0]
    )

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
        balloon.assert_called_once()
        assert balloon.call_args.kwargs["flags"] == wx.ICON_WARNING
        assert profile.name in balloon.call_args.args[1]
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
        pump(app, lambda: tuple(owner.events) == history(root / "state"))
        previous = mounts.store.previous(profile.profile_id)
        assert previous and process.cache.is_dir()
        notification_clock[0] += 31
        process.process.kill()
        process.process.wait(timeout=3)
        if logging_state == "failure":

            def unavailable(*args):
                raise OSError("secret-output-canary")

            monkeypatch.setattr(logger, "info", unavailable)
        elif logging_state == "stalled":
            handler = logger.handlers[0]
            real_emit = handler.emit

            def held(record):
                entered.set()
                assert release.wait(15), "Test-owned logging gate was not released"
                real_emit(record)

            monkeypatch.setattr(handler, "emit", held)
        poll()
        assert not mounts.active()
        assert (
            frame.mounts.observations[profile.profile_id].state
            == MountState.NEEDS_ACTION
        )
        assert mounts.store.previous(profile.profile_id) == previous
        assert process.cache.is_dir()
        # Observation delivery is immediate, even before the log is durable.
        assert len(activities()) == 3 and not ui.activity.pending
        assert balloon.call_count == 2
        assert balloon.call_args.kwargs["flags"] == wx.ICON_WARNING
        if logging_state == "failure":
            pump(app, lambda: owner.activity_issue == Issue.ACTIVITY_STORAGE)
            assert (
                issue_text(Issue.ACTIVITY_STORAGE, owner._)
                in frame.activity_text.GetValue()
            )
            monkeypatch.setattr(logger, "info", logged)
            # The shared writer retries even though no live mount remains.
            clock[0] = 5
            pump(app, lambda: owner.activity_issue == Issue.NONE)
        elif logging_state == "stalled":
            pump(app, entered.is_set)
            assert len(history(root / "state")) < len(owner.events)
            requests = []
            owner.submit(mounts.profiles, requests.append, "mount")
            pump(app, lambda: bool(requests) and not owner.busy)
            assert requests == [(profile,)] and not release.is_set()
            assert wx.Window.FindFocus() == frame.activity_text, focus_state(
                frame.activity_text
            )
            assert mounts.store.previous(profile.profile_id) == previous
            assert process.cache.is_dir()
            release.set()
        assert [item.issue for item in activities()] == [
            Issue.RC,
            Issue.NONE,
            Issue.MOUNT_RECOVERY,
        ]
        ui.loaded = False
        poll()
        assert len(activities()) == 3
        assert balloon.call_count == 2
        assert (
            frame.mounts.observations[profile.profile_id].state
            == MountState.NEEDS_ACTION
        )
        assert mounts.store.previous(profile.profile_id) == previous
        pump(app, lambda: tuple(owner.events) == history(root / "state"))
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
        release.set()
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in logger.handlers:
            handler.close()
