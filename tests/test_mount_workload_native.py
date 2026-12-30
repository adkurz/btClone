"""Real mount ownership and consent remain authoritative across queued actions."""

import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from unittest.mock import MagicMock, Mock, create_autospec

import pytest
import wx
from test_mount_recovery_integration import fixture, idle
from test_native import pump

from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_cache import cache_open_files
from btclone.infrastructure.mount_targets import target_free
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_dialog import confirmation
from btclone.ui.config_operations import ConfigurationOperations
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame

PAYLOAD = b"Retained bytes survive the stale action and reach the backend."


@dataclass
class Workload:
    """One real mount and its native controller across the crash and remount."""

    app: wx.App
    owner: Controller
    service: MountService
    profile: MountProfile
    destination: Path
    errors: list[Issue]
    confirm: Mock

    def worker[T](self, work: Callable[[], T], *, timeout: float = 30) -> T:
        results: list[T] = []
        self.owner.submit(work, results.append, "mount")
        pump(self.app, lambda: not self.owner.busy, timeout=timeout)
        assert not self.errors and len(results) == 1
        return results[0]

    def check_exit_veto(self) -> None:
        self.owner.frame.Close()
        assert not self.owner.closing
        assert self.owner.frame.IsShown() and not self.owner.cancel.is_set()


@pytest.fixture(name="state")
def workload(configs, monkeypatch, language, mode) -> Iterator[Workload]:
    config, service, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=15
    )
    preferences = PreferencesService(
        SqliteSettings(config.repository.directory), WindowsDependencies(config.cancel)
    )
    preferences.select(config.executable.path)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame,
        preferences,
        activity_logger(config.repository.directory),
        config.cancel,
        (),
        configurations=config,
        mounts=service,
    )
    confirm = create_autospec(confirmation, return_value=False)
    state = Workload(app, owner, service, profile, backend / "pending.bin", [], confirm)
    owner.mounts.next_poll = float("inf")
    owner.error = state.errors.append
    monkeypatch.setattr("btclone.ui.mount_controller.confirmation", confirm)
    try:
        frame.Show()
        owner.start()
        pump(app, lambda: not owner.busy and owner.remotes.ready)
        yield state
    finally:
        if owner.busy:
            pump(app, lambda: not owner.busy, timeout=40)
        if service.active():
            if not owner.closing:
                state.errors.clear()
                state.worker(lambda: service.stop(profile.profile_id, force=True))
            else:
                cleanup = threading.Thread(
                    target=lambda: service.stop(profile.profile_id, force=True)
                )
                cleanup.start()
                pump(app, lambda: not cleanup.is_alive(), timeout=15)
                cleanup.join()
        if not owner.closing:
            owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in owner.logger.handlers:
            handler.close()


def _veto_exit_during_launch(state: Workload, monkeypatch: pytest.MonkeyPatch) -> None:
    service, owner = state.service, state.owner
    identity = state.profile.profile_id
    entered, release = threading.Event(), threading.Event()
    real_start = service._start

    def gated(*args, **kwargs):
        entered.set()
        if not release.wait(5):
            raise RuntimeError("test preflight gate timed out")
        return real_start(*args, **kwargs)

    started = []
    with monkeypatch.context() as patch:
        patch.setattr(service, "_start", gated)
        owner.submit(
            lambda: service.start(identity), started.append, "mount", background=True
        )
        try:
            pump(state.app, entered.is_set)
            assert service.launch_pending() and not service.active()
            state.check_exit_veto()
        finally:
            release.set()
        pump(state.app, lambda: not owner.busy, timeout=30)
    assert not state.errors and len(started) == 1 and started[0].ready
    assert not service.launch_pending()
    owner.mounts.reload(select=identity)
    pump(state.app, lambda: not owner.busy)


def _reject_stale_protection_change(
    state: Workload, monkeypatch: pytest.MonkeyPatch, mode: ConfigProtectionMode
) -> None:
    service, owner = state.service, state.owner
    process = service.processes[state.profile.profile_id]

    def snapshot():
        binding = service.configurations.repository.active()
        return observe(Path(binding.path)), binding.credential

    original = state.worker(snapshot)
    operations = ConfigurationOperations(owner.configuration)
    target = (
        ConfigProtectionMode.ENCRYPTED
        if mode == ConfigProtectionMode.PLAINTEXT
        else ConfigProtectionMode.PLAINTEXT
    )
    mutation = MagicMock(side_effect=OperationError(Issue.UNEXPECTED))
    with monkeypatch.context() as patch:
        patch.setattr(owner.configuration, "shared_confirmation", lambda title: True)
        patch.setattr(owner.configuration, "plaintext_consent", lambda: True)
        patch.setattr(
            "btclone.ui.config_operations.password_dialog",
            lambda *args, **kw: "Not-used test password!",
        )
        patch.setattr(operations.transactions, "change_protection", mutation)
        # Only the GUI sees an idle snapshot. The worker must protect the live mount.
        with monkeypatch.context() as gui:
            gui.setattr(service, "active", lambda: False)
            operations.change(target)
        pump(
            state.app,
            lambda: bool(state.errors) and not owner.busy and owner.mounts.loaded,
        )
    assert state.errors == [Issue.MOUNT_BUSY]
    state.errors.clear()
    owner.mounts.next_poll = float("inf")
    mutation.assert_not_called()
    assert service.processes[state.profile.profile_id] is process
    assert state.worker(process.alive)
    assert state.worker(snapshot) == original
    state.confirm.assert_not_called()


def _crash_with_queued_write(service: MountService, identity: str) -> tuple[str, str]:
    """Run on the worker and wait for Windows to release the drive and cache."""
    service.supervisor.enable(identity)
    process = service.processes[identity]
    (Path(process.target + "\\") / "pending.bin").write_bytes(PAYLOAD)
    deadline = time.monotonic() + 5
    while service.inspect(identity).writes.queued != 1:
        assert time.monotonic() < deadline, "Write was not queued before the crash"
        time.sleep(0.1)
    retained = service.store.previous(identity)
    assert retained is not None
    process.process.kill()
    process.process.wait(timeout=3)
    service.inspect(identity)
    deadline = time.monotonic() + 10
    while True:
        try:
            target_free(process.target)
            if cache_open_files(process.cache) is not False:
                raise OperationError(Issue.MOUNT_BUSY)
            return retained
        except OperationError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


def _cancel_recovery_after_exit_veto(
    state: Workload, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Foreground recovery owns the launch even before start() enters its scope."""
    service, owner = state.service, state.owner
    identity = state.profile.profile_id
    entered, release = threading.Event(), threading.Event()

    def cancelled_start(*args, **kwargs):
        entered.set()
        if not release.wait(5):
            raise RuntimeError("foreground preflight gate timed out")
        raise OperationError(Issue.CANCELLED)

    def retry_due_recovery():
        recovering = service.supervisor.inspect(identity)
        assert recovering.state == MountState.RECOVERING
        service.supervisor.monotonic_due[identity] = 0
        return service.supervisor.inspect(identity)

    results = []
    with monkeypatch.context() as patch:
        patch.setattr(service, "start", cancelled_start)
        owner.submit(retry_due_recovery, results.append, "mount")
        try:
            pump(state.app, entered.is_set)
            assert owner.busy and not owner.background
            assert not service.active() and not service.launch_pending()
            assert service.supervisor.pending()
            state.check_exit_veto()
        finally:
            release.set()
        pump(state.app, lambda: not owner.busy)
    assert len(results) == 1 and results[0].issue == Issue.CANCELLED
    assert not results[0].automatic and not state.errors
    assert not service.active()


def _retry_stale_row(state: Workload) -> None:
    """A retry on a stale live row may only refresh it."""
    owner = state.owner
    observations = owner.frame.mounts.observations
    identity = state.profile.profile_id
    stale = observations[identity]
    assert stale.pid
    observations[identity] = replace(stale, issue=Issue.RC)
    owner.mounts.retry_live(state.profile)
    pump(
        state.app,
        lambda: (
            not owner.busy and owner.frame.mounts.observations[identity].pid is None
        ),
    )
    assert not state.service.active()
    state.confirm.assert_not_called()
    assert not state.worker(state.destination.exists)


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_pending_exit_and_stale_actions_preserve_real_queued_writes(
    state: Workload, monkeypatch, mode
):
    owner, service = state.owner, state.service
    identity = state.profile.profile_id

    _veto_exit_during_launch(state, monkeypatch)
    _reject_stale_protection_change(state, monkeypatch, mode)
    retained = state.worker(lambda: _crash_with_queued_write(service, identity))
    _cancel_recovery_after_exit_veto(state, monkeypatch)
    _retry_stale_row(state)
    assert state.worker(lambda: service.store.previous(identity)) == retained

    # Only an explicit Mount on the refreshed row should resume the upload.
    owner.mounts.start()
    pump(
        state.app,
        lambda: not owner.busy and bool(owner.frame.mounts.observations[identity].pid),
        timeout=30,
    )
    assert not state.errors
    state.confirm.assert_not_called()
    assert state.worker(lambda: service.store.previous(identity)) == retained
    state.worker(
        lambda: idle(service, identity, uploaded=state.destination), timeout=40
    )
    assert state.worker(state.destination.read_bytes) == PAYLOAD
    stopped = state.worker(lambda: service.stop(identity, writers_closed=True))
    assert stopped.state == MountState.STOPPED and stopped.issue == Issue.NONE
    assert state.worker(lambda: service.store.previous(identity)) is None
