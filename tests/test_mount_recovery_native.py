"""Native recovery preferences, retained cache use and focus restoration."""

import time
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest
import wx
from native_context_helpers import context_command
from test_mount_recovery_integration import fixture
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import MountState
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.credentials import backend as credential_backend
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_targets import target_free
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_dialog import confirmation
from btclone.ui.config_operations import ConfigurationOperations
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_native_recovery_actions_are_explicit_and_restore_focus(
    configs, monkeypatch, language, mode
):
    config, service, profile, _ = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH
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
    errors = []
    owner.error = errors.append
    accepted = [False]
    confirmations = []

    def confirm(parent, title, message):
        confirmations.append((title, message))
        return accepted[0]

    monkeypatch.setattr(
        "btclone.ui.mount_controller.confirmation",
        create_autospec(confirmation, side_effect=confirm),
    )

    def worker(work):
        results = []
        owner.submit(work, results.append, "mount")
        pump(app, lambda: not owner.busy)
        assert not errors
        assert len(results) == 1
        return results[0]

    frame.Show()
    owner.start()
    pump(app, lambda: not owner.busy and owner.remotes.ready)
    try:
        ui.reload(select=profile.profile_id)
        pump(app, lambda: not owner.busy)
        frame.mounts.table.SetFocus()
        app.Yield()
        context_command(monkeypatch, frame.mounts.table, ui.captions["automatic"])
        assert confirmations and not worker(lambda: service.supervisor.pending())
        accepted[0] = True
        context_command(monkeypatch, frame.mounts.table, ui.captions["automatic"])
        pump(app, lambda: not owner.busy)
        assert not worker(service.active)
        assert worker(service.profiles)[0].automatic_recovery
        assert not worker(service.supervisor.pending)
        assert not frame.mounts.observations[profile.profile_id].automatic
        assert ui.availability(ui.view.selected())["disable"]
        assert (
            frame.translation.gettext(
                "Automatic recovery is saved as enabled for this profile."
            )
            in frame.mounts.status.text
        )
        ui.start()
        pump(app, lambda: not owner.busy)
        assert worker(service.supervisor.pending)
        assert frame.mounts.observations[profile.profile_id].automatic
        enabled_text = frame.translation.gettext(
            "Automatic recovery is active for this mount."
        )
        assert enabled_text in frame.mounts.status.text
        assert ui.availability(ui.view.selected())["disable"]
        assert wx.Window.FindFocus() == frame.mounts.table
        context_command(monkeypatch, frame.mounts.table, ui.captions["disable"])
        pump(app, lambda: not owner.busy)
        assert not worker(lambda: service.supervisor.pending())
        assert not frame.mounts.observations[profile.profile_id].automatic
        assert (
            frame.translation.gettext("Automatic recovery is inactive for this mount.")
            in frame.mounts.status.text
        )
        assert not ui.availability(ui.view.selected())["disable"]
        assert not worker(service.profiles)[0].automatic_recovery

        # A partial save must invalidate even a loaded list instead of leaving
        # the old saved/active state actionable after the worker reports failure.
        context_command(monkeypatch, frame.mounts.table, ui.captions["automatic"])
        pump(app, lambda: not owner.busy)
        assert worker(service.supervisor.pending)
        with monkeypatch.context() as failure:
            failure.setattr(
                service.supervisor.store,
                "write",
                MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
            )
            context_command(failure, frame.mounts.table, ui.captions["disable"])
            pump(app, lambda: not owner.busy and bool(errors))
        assert errors == [Issue.STATE_STORAGE]
        errors.clear()
        pump(app, lambda: not owner.busy and ui.loaded)
        assert not frame.mounts.rows[0].automatic_recovery
        assert not frame.mounts.observations[profile.profile_id].automatic
        assert not worker(service.supervisor.pending)
        assert wx.Window.FindFocus() == frame.mounts.table

        def crash():
            process = service.processes[profile.profile_id]
            retained = service.store.previous(profile.profile_id)
            process.process.kill()
            process.process.wait(timeout=5)
            deadline = time.monotonic() + 10
            while process.filesystem_ready() and time.monotonic() < deadline:
                time.sleep(0.1)
            service.inspect(profile.profile_id)
            target_free(process.target)
            return retained

        retained = worker(crash)
        assert retained is not None
        ui.reload()
        pump(app, lambda: not owner.busy)
        accepted[0] = False
        previous_confirmations = len(confirmations)
        ui.handlers["start"](None)
        pump(
            app,
            lambda: (
                not owner.busy and frame.mounts.observations[profile.profile_id].ready
            ),
            timeout=30,
        )
        assert len(confirmations) == previous_confirmations
        assert worker(service.active)
        assert worker(lambda: service.processes[profile.profile_id].cache) == Path(
            retained[1]
        )
        assert not frame.mounts.observations[profile.profile_id].automatic
        assert wx.Window.FindFocus() == frame.mounts.table
    finally:
        if service.active():
            worker(lambda: service.stop(profile.profile_id, force=True))
        owner.closing = True
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in owner.logger.handlers:
            handler.close()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_native_protection_change_coordinates_live_mounts(
    configs, monkeypatch, language, mode
):
    config, service, profile, _ = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH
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
    owner.mounts.next_poll = float("inf")
    errors, decisions, confirmations = [], [False], []
    owner.error = errors.append

    def confirm(parent, title, message):
        confirmations.append((title, message))
        return decisions.pop(0)

    monkeypatch.setattr(
        "btclone.ui.config_operations.confirmation",
        create_autospec(confirmation, side_effect=confirm),
    )
    monkeypatch.setattr(
        "btclone.ui.config_operations.password_dialog",
        lambda *args, **kw: "Native mount recovery conversion password!",
    )
    monkeypatch.setattr(
        owner.configuration, "shared_confirmation", lambda caption: True
    )
    monkeypatch.setattr(owner.configuration, "plaintext_consent", lambda: True)

    def worker(work):
        result = []
        owner.submit(work, result.append, "mount")
        pump(app, lambda: not owner.busy, timeout=30)
        assert not errors and len(result) == 1
        return result[0]

    frame.Show()
    owner.start()
    pump(app, lambda: not owner.busy and owner.remotes.ready)
    try:
        assert worker(lambda: service.start(profile.profile_id)).ready
        original = worker(lambda: service.processes[profile.profile_id])
        operations = ConfigurationOperations(owner.configuration)
        target = (
            ConfigProtectionMode.ENCRYPTED
            if mode == ConfigProtectionMode.PLAINTEXT
            else ConfigProtectionMode.PLAINTEXT
        )
        operations.change(target)
        assert (
            not owner.busy
            and worker(lambda: service.processes[profile.profile_id]) is original
        )
        assert (
            len(confirmations) == 1
        )  # Cancelled stop consent cannot reach a transaction.
        decisions.extend([True, True])
        if target == ConfigProtectionMode.ENCRYPTED:
            # Explicit conversion is authorized to initialize the real vault.
            monkeypatch.setattr(
                "btclone.infrastructure.credentials.backend", credential_backend
            )
        operations.change(target)
        pump(app, lambda: not owner.busy, timeout=40)
        assert not errors
        assert len(confirmations) == 3 and not decisions
        binding = worker(config.repository.active)
        assert binding.observation.protection == target
        new_process = worker(lambda: service.processes[profile.profile_id])
        assert new_process is not original and worker(new_process.filesystem_ready)
        assert ("--password-command" in new_process.process.args) == (
            target == ConfigProtectionMode.ENCRYPTED
        )
        assert owner.configuration.current.binding == binding
        assert not worker(service.supervisor.pending)
        owner.mounts.next_poll = float("inf")
        owner.mounts.reload(select=profile.profile_id)
        pump(app, lambda: not owner.busy)
        monkeypatch.setattr(
            "btclone.ui.mount_controller.confirmation",
            create_autospec(confirmation, return_value=True),
        )

        def unavailable():
            raise OperationError(Issue.VERSION)

        monkeypatch.setattr(service, "revalidate_executable", unavailable)
        owner.mounts.remount()
        pump(
            app,
            lambda: bool(errors) and owner.mounts.loaded and not owner.busy,
            timeout=30,
        )
        assert errors == [Issue.VERSION]
        row = frame.mounts.observations[profile.profile_id]
        assert row.state == MountState.NEEDS_ACTION and row.issue == Issue.VERSION
        assert row.pid is None and not service.active() and not owner.mounts.starting
        assert not owner.mounts.availability(frame.mounts.selected())["cancel"]
        assert owner.mounts.availability(frame.mounts.selected())["edit"]
        errors.clear()
    finally:
        if service.active():
            worker(lambda: service.stop(profile.profile_id, force=True))
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in owner.logger.handlers:
            handler.close()
