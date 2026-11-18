"""Real mount ownership and consent remain authoritative across queued actions."""

import threading
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest
import wx
from test_mount_recovery_integration import fixture, idle
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import MountState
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


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_pending_exit_and_stale_actions_preserve_real_queued_writes(
    configs, monkeypatch, language, mode
):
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
    ui = owner.mounts
    ui.next_poll = float("inf")
    errors, confirmations = [], []
    owner.error = errors.append

    def confirm(parent, title, message):
        confirmations.append((title, message))
        return False

    monkeypatch.setattr(
        "btclone.ui.mount_controller.confirmation",
        create_autospec(confirmation, side_effect=confirm),
    )
    entered, release = threading.Event(), threading.Event()
    foreground_entered, foreground_release = threading.Event(), threading.Event()

    def worker(work, timeout=30):
        results = []
        owner.submit(work, results.append, "mount")
        pump(app, lambda: not owner.busy, timeout=timeout)
        assert not errors and len(results) == 1
        return results[0]

    frame.Show()
    owner.start()
    pump(app, lambda: not owner.busy and owner.remotes.ready)
    try:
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
                lambda: service.start(profile.profile_id),
                started.append,
                "mount",
                background=True,
            )
            pump(app, entered.is_set)
            assert service.launch_pending() and not service.active()
            frame.Close()
            assert not owner.closing and frame.IsShown() and not owner.cancel.is_set()
            release.set()
            pump(app, lambda: not owner.busy, timeout=30)
        assert not errors and len(started) == 1 and started[0].ready
        assert not service.launch_pending()
        ui.reload(select=profile.profile_id)
        pump(app, lambda: not owner.busy)
        process = service.processes[profile.profile_id]
        original = worker(
            lambda: (
                observe(Path(config.repository.active().path)),
                config.repository.active().credential,
            )
        )

        # Simulate the GUI's no-workload snapshot while the actual owned process
        # already exists by execution. The production worker must refuse stop.
        operations = ConfigurationOperations(owner.configuration)
        monkeypatch.setattr(
            owner.configuration, "shared_confirmation", lambda title: True
        )
        monkeypatch.setattr(owner.configuration, "plaintext_consent", lambda: True)
        monkeypatch.setattr(
            "btclone.ui.config_operations.password_dialog",
            lambda *args, **kw: "Not-used test password!",
        )
        mutation = MagicMock(side_effect=OperationError(Issue.UNEXPECTED))
        monkeypatch.setattr(operations.transactions, "change_protection", mutation)
        target_mode = (
            ConfigProtectionMode.ENCRYPTED
            if mode == ConfigProtectionMode.PLAINTEXT
            else ConfigProtectionMode.PLAINTEXT
        )
        with monkeypatch.context() as patch:
            patch.setattr(service, "active", lambda: False)
            operations.change(target_mode)
        pump(app, lambda: bool(errors) and not owner.busy and ui.loaded)
        assert errors == [Issue.MOUNT_BUSY]
        errors.clear()
        ui.next_poll = float("inf")
        mutation.assert_not_called()
        assert service.processes[profile.profile_id] is process and worker(
            process.alive
        )
        assert (
            worker(
                lambda: (
                    observe(Path(config.repository.active().path)),
                    config.repository.active().credential,
                )
            )
            == original
        )
        assert not confirmations

        payload = b"Retained bytes survive the stale action and reach the backend."

        def write_and_crash():
            (Path(process.target + "\\") / "pending.bin").write_bytes(payload)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if service.inspect(profile.profile_id).writes.queued == 1:
                    break
                time.sleep(0.1)
            assert service.inspect(profile.profile_id).writes.queued == 1
            retained = service.store.previous(profile.profile_id)
            process.process.kill()
            process.process.wait(timeout=3)
            service.inspect(profile.profile_id)
            deadline = time.monotonic() + 10
            while True:
                try:
                    target_free(process.target)
                    if cache_open_files(process.cache) is not False:
                        raise OperationError(Issue.MOUNT_BUSY)
                    break
                except OperationError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
            return retained

        worker(lambda: service.supervisor.enable(profile.profile_id))
        retained = worker(write_and_crash)

        # An explicit status request can perform automatic recovery just like a
        # background poll. Exit must wait even before start() enters its scope.
        def cancelled_start(*args, **kwargs):
            foreground_entered.set()
            if not foreground_release.wait(5):
                raise RuntimeError("foreground preflight gate timed out")
            raise OperationError(Issue.CANCELLED)

        def retry_due_recovery():
            identity = profile.profile_id
            recovering = service.supervisor.inspect(identity)
            assert recovering.state == MountState.RECOVERING
            service.supervisor.monotonic_due[identity] = 0
            return service.supervisor.inspect(identity)

        foreground_results = []
        with monkeypatch.context() as patch:
            patch.setattr(service, "start", cancelled_start)
            owner.submit(retry_due_recovery, foreground_results.append, "mount")
            pump(app, foreground_entered.is_set)
            assert owner.busy and not owner.background
            assert not service.active() and not service.launch_pending()
            assert service.supervisor.pending()
            frame.Close()
            assert not owner.closing and frame.IsShown() and not owner.cancel.is_set()
            foreground_release.set()
            pump(app, lambda: not owner.busy)
        assert len(foreground_results) == 1
        assert foreground_results[0].issue == Issue.CANCELLED
        assert not foreground_results[0].automatic and not errors
        assert not service.active()
        stale = frame.mounts.observations[profile.profile_id]
        assert stale.pid
        frame.mounts.observations[profile.profile_id] = replace(stale, issue=Issue.RC)
        ui.retry_live(profile)  # Stale live row: this must only inspect.
        pump(
            app,
            lambda: (
                not owner.busy
                and frame.mounts.observations[profile.profile_id].pid is None
            ),
        )
        assert not service.active() and not confirmations
        assert worker(lambda: service.store.previous(profile.profile_id)) == retained
        assert not worker(lambda: (backend / "pending.bin").exists())
        # Mount from the current retained row uses the cache immediately.
        ui.start()
        pump(
            app,
            lambda: (
                not owner.busy
                and bool(frame.mounts.observations[profile.profile_id].pid)
            ),
            timeout=30,
        )
        assert not confirmations and not errors
        assert worker(lambda: service.store.previous(profile.profile_id)) == retained
        worker(lambda: idle(service, profile.profile_id), timeout=40)
        assert worker(lambda: (backend / "pending.bin").read_bytes()) == payload
        stopped = worker(lambda: service.stop(profile.profile_id, writers_closed=True))
        assert stopped.state == MountState.STOPPED and stopped.issue == Issue.NONE
        assert worker(lambda: service.store.previous(profile.profile_id)) is None
    finally:
        release.set()
        foreground_release.set()
        if owner.busy:
            pump(app, lambda: not owner.busy, timeout=40)
        if service.active():
            if not owner.closing:
                errors.clear()
                worker(lambda: service.stop(profile.profile_id, force=True))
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
