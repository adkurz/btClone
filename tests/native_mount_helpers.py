"""Isolated real mount UI setup and serialized fixture I/O for native tests."""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import create_autospec

import pytest
import wx
from remote_servers import oauth_token
from test_crypt_remotes_integration import ready
from test_native import pump

from btclone.application.configurations import ConfigBindingService
from btclone.application.mounts import MountService
from btclone.application.remotes import RemoteService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_dialog import confirmation
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame

# Keep every source/protection pair while all native workflows use English.
MOUNT_CASES = (
    (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT, Language.ENGLISH),
    (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.ENCRYPTED, Language.ENGLISH),
    (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.PLAINTEXT, Language.ENGLISH),
    (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED, Language.ENGLISH),
    (
        ConfigSourceMode.MANAGED_PRIVATE,
        ConfigProtectionMode.PLAINTEXT,
        Language.ENGLISH,
    ),
    (
        ConfigSourceMode.MANAGED_PRIVATE,
        ConfigProtectionMode.ENCRYPTED,
        Language.ENGLISH,
    ),
)

# Source-independent UI mechanics need real plaintext and encrypted services,
# not every source/protection combination. Keep discovery and explicit-path use
# represented here; MOUNT_CASES remains the full mount/transfer safety matrix.
UI_CASES = (
    (ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT, Language.ENGLISH),
    (ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED, Language.ENGLISH),
)


@dataclass
class NativeMount:
    """Own one test's configuration, real processes, frame and result capture."""

    app: wx.App
    config: ConfigBindingService
    remotes: RemoteService
    mounts: MountService
    owner: Controller
    backend: Path
    root: Path
    errors: list[Issue]
    details: list[str]
    confirmed: list[str]

    def read_on_worker[T](self, work: Callable[[], T], *, timeout: float = 8) -> T:
        """Run fixture I/O through the real worker while native events run."""
        gui_thread = threading.get_ident()
        found: list[T] = []

        def checked() -> T:
            assert threading.get_ident() != gui_thread
            return work()

        self.owner.submit(checked, found.append, "configuration")
        # A fresh background poll can start before MainLoop finishes exiting.
        # Wait for this request's own delivery, not a transient global idle bit.
        pump(self.app, lambda: bool(found) or bool(self.errors), timeout=timeout)
        assert len(found) == 1 and not self.errors
        return found[0]


@pytest.fixture
def native_mount(configs, monkeypatch, language, mode, source):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    command(
        config.context(config.repository.active()),
        ("config", "update", "disk", "token", oauth_token()),
        config.cancel,
    )
    config.reload()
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
    state = NativeMount(app, config, remotes, mounts, owner, backend, root, [], [], [])
    owner.error = state.errors.append
    monkeypatch.setattr(
        "btclone.ui.mount_controller.show_details",
        lambda *args, **kwargs: state.details.append(args[-1]),
    )

    def consent(parent, title, message):
        state.confirmed.append(title)
        return True

    monkeypatch.setattr(
        "btclone.ui.mount_controller.confirmation",
        create_autospec(confirmation, side_effect=consent),
    )
    try:
        frame.Show()
        app.Yield()
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
        owner.start()
        pump(
            app,
            lambda: not owner.busy and owner.remotes.ready and owner.mounts.loaded,
        )
        # Freeze periodic checks only after the initial mount list is ready.
        owner.mounts.next_poll = float("inf")
        yield state
    finally:
        try:
            if not owner.closing:
                owner.closing = True
                owner._dispose()
            owner.executor.shutdown(wait=True)
            if mounts.active():
                mounts.stop(next(iter(mounts.processes)), force=True)
        finally:
            owner.operation_activity.close(timeout=5)
            app.Yield()
            app.Destroy()
            for handler in logger.handlers:
                handler.close()
