"""Native Activity delivery across RC faults, process exit and logging failures."""

import threading
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
import wx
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
from btclone.infrastructure.mount_process import MountProcess
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import activity_text, issue_text


@dataclass
class ActivityMount:
    """Keep the original process and cache available after supervision detects exit."""

    app: wx.App
    owner: Controller
    profile: MountProfile
    process: MountProcess
    directory: Path
    balloon: Mock
    errors: list[Issue]
    writer_threads: list[int]
    now: float = 0

    def poll(self) -> None:
        ui = self.owner.mounts
        ui.next_poll = 0
        ui.poll()
        assert self.owner.busy
        ui.next_poll = float("inf")
        pump(self.app, lambda: not self.owner.busy)

    def transitions(self) -> list[tuple[str, Issue]]:
        return [
            (event.code, event.issue)
            for event in self.owner.events
            if event.code in {"mount_attention", "mount_restored"}
        ]

    def wait_for_history(self) -> None:
        pump(self.app, lambda: tuple(self.owner.events) == history(self.directory))

    def check_recovery(self, previous: tuple[str, str]) -> None:
        identity = self.profile.profile_id
        assert (
            self.owner.frame.mounts.observations[identity].state
            == MountState.NEEDS_ACTION
        )
        assert self.owner.mounts.service.store.previous(identity) == previous
        assert self.process.cache.is_dir()


@pytest.fixture(name="state")
def activity_mount(configs, monkeypatch, language, mode) -> Iterator[ActivityMount]:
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
    writer_threads = []
    real_info = logger.info

    def logged(*args):
        writer_threads.append(threading.get_ident())
        real_info(*args)

    try:
        frame.Show()
        app.Yield()
        tray = owner.desktop.tray
        assert tray.installed
        balloon = Mock()
        monkeypatch.setattr(tray, "ShowBalloon", balloon)
        monkeypatch.setattr(logger, "info", logged)
        owner.start()
        pump(app, lambda: not owner.busy and owner.remotes.ready)
        ui.reload()
        pump(app, lambda: not owner.busy and bool(frame.mounts.rows))
        frame.mounts.table.Select(0)
        ui.start()
        pump(app, lambda: not owner.busy and mounts.active(), timeout=20)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        # Realize the new page before selecting text in the Activity control.
        app.Yield()
        frame.activity_text.SetFocus()
        app.Yield()
        state = ActivityMount(
            app,
            owner,
            profile,
            mounts.processes[profile.profile_id],
            root / "state",
            balloon,
            errors,
            writer_threads,
        )
        monkeypatch.setattr(
            "btclone.ui.mount_notifications.monotonic", lambda: state.now
        )
        yield state
    finally:
        try:
            owner._dispose()
            owner.executor.shutdown(wait=True)
            if mounts.active():
                mounts.stop(profile.profile_id, force=True)
        finally:
            owner.operation_activity.close(timeout=5)
            app.Yield()
            app.Destroy()
            for handler in logger.handlers:
                handler.close()


def _check_rc_recovery(state: ActivityMount) -> None:
    owner = state.owner
    control = owner.frame.activity_text
    state.poll()
    assert not state.transitions()
    clock = SimpleNamespace(monotonic=lambda: state.now)
    with (
        patch.object(state.process, "call", side_effect=OperationError(Issue.RC)),
        patch("btclone.application.mounts.time", clock),
    ):
        state.poll()
        observed = owner.frame.mounts.observations[state.profile.profile_id]
        assert observed.state == MountState.DEGRADED
        assert state.transitions() == [("mount_attention", Issue.RC)]
        state.balloon.assert_not_called()

        state.now += 10
        state.poll()
        state.balloon.assert_called_once()
        assert state.balloon.call_args.kwargs["flags"] == wx.ICON_WARNING
        assert state.profile.name in state.balloon.call_args.args[1]
        text = control.GetValue()
        assert issue_text(Issue.RC, owner._) in text
        assert activity_text("mount_attention", owner._) in text

        control.SetSelection(0, 5)
        with patch.object(control, "ChangeValue", wraps=control.ChangeValue) as change:
            state.poll()
            change.assert_not_called()
        assert control.GetSelection() == (0, 5)
        assert control.GetValue() == text

    state.poll()
    assert state.transitions() == [
        ("mount_attention", Issue.RC),
        ("mount_restored", Issue.NONE),
    ]
    state.poll()
    assert len(state.transitions()) == 2
    state.wait_for_history()


def _observe_exit(state: ActivityMount, previous: tuple[str, str]) -> None:
    """The UI must report the exit before a blocked or failed write can finish."""
    state.poll()
    assert not state.owner.mounts.service.active()
    state.check_recovery(previous)
    assert not state.owner.mounts.activity.pending
    assert state.transitions() == [
        ("mount_attention", Issue.RC),
        ("mount_restored", Issue.NONE),
        ("mount_attention", Issue.MOUNT_RECOVERY),
    ]
    assert state.balloon.call_count == 2
    assert state.balloon.call_args.kwargs["flags"] == wx.ICON_WARNING


def _check_write_retry(state: ActivityMount, previous: tuple[str, str]) -> None:
    owner = state.owner
    with patch("btclone.infrastructure.operation_activity.time") as clock:
        clock.monotonic.return_value = 0
        failure = OSError("secret-output-canary")
        with patch.object(owner.logger, "info", side_effect=failure):
            _observe_exit(state, previous)
            pump(state.app, lambda: owner.activity_issue == Issue.ACTIVITY_STORAGE)
            assert (
                issue_text(Issue.ACTIVITY_STORAGE, owner._)
                in owner.frame.activity_text.GetValue()
            )
        # The shared writer retries even though no live mount remains.
        clock.monotonic.return_value = 5
        pump(state.app, lambda: owner.activity_issue == Issue.NONE)


def _check_stalled_writer(state: ActivityMount, previous: tuple[str, str]) -> None:
    owner = state.owner
    entered, release = threading.Event(), threading.Event()
    handler = owner.logger.handlers[0]
    real_emit = handler.emit

    def held(record):
        entered.set()
        assert release.wait(15), "Test-owned logging gate was not released"
        real_emit(record)

    with patch.object(handler, "emit", held):
        try:
            _observe_exit(state, previous)
            pump(state.app, entered.is_set)
            assert len(history(state.directory)) < len(owner.events)
            requests = []
            owner.submit(owner.mounts.service.profiles, requests.append, "mount")
            pump(state.app, lambda: bool(requests) and not owner.busy)
            assert requests == [(state.profile,)] and not release.is_set()
            state.check_recovery(previous)
        finally:
            release.set()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("logging_state", ["normal", "failure", "stalled"])
def test_background_faults_persist_once_without_recovery_loss(
    state: ActivityMount, logging_state: str
):
    _check_rc_recovery(state)

    ui = state.owner.mounts
    previous = ui.service.store.previous(state.profile.profile_id)
    assert previous and state.process.cache.is_dir()
    state.now += 31  # Past the notification cooldown for the earlier RC fault.
    state.process.process.kill()
    state.process.process.wait(timeout=3)
    if logging_state == "failure":
        _check_write_retry(state, previous)
    elif logging_state == "stalled":
        _check_stalled_writer(state, previous)
    else:
        _observe_exit(state, previous)

    ui.loaded = False
    state.poll()
    assert len(state.transitions()) == 3
    assert state.balloon.call_count == 2
    state.check_recovery(previous)
    state.wait_for_history()
    content = (state.directory / "activity.jsonl").read_text(encoding="utf-8")
    displayed = state.owner.frame.activity_text.GetValue()
    for secret in (
        state.profile.name,
        "secret-output-canary",
        "Disposable-config-unlock",
    ):
        assert secret not in content and secret not in displayed
    assert state.writer_threads and threading.get_ident() not in state.writer_threads
    assert not state.errors
