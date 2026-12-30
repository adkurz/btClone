"""Production composition root and scoped no-GUI helper dispatch."""

import argparse
import os
import sys
import threading
from contextlib import ExitStack
from pathlib import Path

import win32event
import wx

from btclone.application.configurations import ConfigBindingService
from btclone.application.mounts import MountService
from btclone.application.scheduling import Scheduler
from btclone.application.services import PreferencesService
from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, Language, OperationError, language_preference
from btclone.infrastructure.activity import activity_logger, history, record
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.frozen_runtime import (
    application_version,
    prepare_external_program_runtime,
)
from btclone.infrastructure.instance import SingleInstance
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.logon import logon_identity
from btclone.infrastructure.paths import (
    private_config_directory,
    resolve_state_directory,
    state_directory,
)
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.user_data_access import user_data_access
from btclone.infrastructure.windows_shutdown import configure_shutdown_order
from btclone.ui import theme
from btclone.ui.controller import Controller
from btclone.ui.dialogs import show_error
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text


def main() -> int:
    parser = argparse.ArgumentParser(description="Native btClone")
    parser.add_argument(
        "--state-dir", type=Path, help="Isolated absolute directory for verification"
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help="Run automounts and schedules configured for Windows login",
    )
    parser.add_argument("--config-password", nargs=6, help=argparse.SUPPRESS)
    parser.add_argument("--ssh-host-key", nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--verify-configuration", help=argparse.SUPPRESS)
    parser.add_argument("--verify-remotes", help=argparse.SUPPRESS)
    parser.add_argument(
        "--remove-user-data", choices=("confirmed",), help=argparse.SUPPRESS
    )
    parser.add_argument(
        "--smoke-seconds",
        type=int,
        default=0,
        help="Close after real discovery, for packaging verification",
    )
    parser.add_argument(
        "--language",
        type=language_preference,
        help="Temporary language override for verification",
    )
    args = parser.parse_args()
    helper_result = _dispatch_helper(args)
    if helper_result is not None:
        return helper_result
    if os.name != "nt":
        parser.error("Windows is required")
    cancel = threading.Event()
    instance = None
    logger = None
    translation = Translation(Language.SYSTEM)
    app = None
    runtime = ExitStack()
    try:
        _prepare_interactive_runtime(runtime)
        directory = resolve_state_directory(args.state_dir or state_directory())
        instance = SingleInstance(directory)
        if not instance.primary:
            if args.login:
                return 0
            if not instance.activate():
                raise OperationError(Issue.ACTIVATION)
            return 0
        store = SqliteSettings(directory)
        probe = WindowsDependencies(cancel)
        service = PreferencesService(store, probe)
        translation = Translation(args.language or service.settings.language)
        logger = activity_logger(directory)
        events = history(directory)
        events += (record(logger, "startup", configure_shutdown_order()),)
        if translation.catalog_failed:
            events += (record(logger, "catalog"),)
        configurations = ConfigBindingService(
            ConfigRepository(directory),
            WindowsCredentialStore(),
            cancel,
            directory / "private-configurations"
            if args.state_dir and directory != state_directory().resolve()
            else private_config_directory(),
        )
        mounts = MountService(configurations)
        transfers = TransferService(
            configurations, queue_preferences=service.settings.queue_preferences
        )
        login_key = ""
        if args.login:
            try:
                login_key = logon_identity(cancel)
            except OperationError:
                # Missing logon evidence disables that trigger, not the GUI,
                # ordinary schedules, plaintext operation or safe supervision.
                events += (record(logger, "login", Issue.LOGIN_STARTUP),)
        scheduler = Scheduler(transfers, login_key=login_key)
        version = application_version()
        app = wx.App(False)
        theme.apply_to_app(app, service.settings.appearance)
        app.SetAppName("btClone")
        app.SetAppDisplayName("btClone")
        ui_language = translation.ui_language
        language_info = wx.Locale.FindLanguageInfo(
            ui_language
        ) or wx.Locale.FindLanguageInfo(ui_language.split("_", 1)[0])
        wx_locale = wx.Locale(
            language_info.Language if language_info else wx.LANGUAGE_ENGLISH
        )
        frame = MainFrame(translation, service.settings.language, version=version)
        controller = Controller(
            frame,
            service,
            logger,
            cancel,
            events,
            configurations=configurations,
            mounts=mounts,
            login=args.login,
            transfers=transfers,
            scheduler=scheduler,
        )
        instance.listen(
            lambda: wx.CallAfter(frame.activate) if not controller.closing else None
        )
        if not (args.login and controller.desktop.tray.installed):
            frame.Show()
        controller.start()
        if args.smoke_seconds:
            wx.CallLater(max(args.smoke_seconds, 1) * 1000, _close_smoke, controller)
        app.MainLoop()
        # Keep wx.Locale alive until all native controls have been destroyed.
        del wx_locale
        return 0
    except Exception as exc:
        app = _show_startup_error(app, translation, exc)
        return 1
    finally:
        cancel.set()
        if instance:
            instance.close()
        if logger:
            for handler in logger.handlers:
                handler.close()
        runtime.close()


def _prepare_interactive_runtime(runtime: ExitStack) -> None:
    runtime.enter_context(user_data_access())
    if getattr(sys, "frozen", False):
        # Inno Setup checks for presence. Windows releases the handle at
        # process exit, after the manager has finished shutting down.
        win32event.CreateMutex(None, False, r"Local\btClone.Setup.Application").Detach()
    prepare_external_program_runtime()


def _dispatch_helper(args: argparse.Namespace) -> int | None:
    """Dispatch scoped no-GUI helpers before requiring an interactive Windows app."""
    if args.remove_user_data:
        from btclone.infrastructure.uninstall_data import run

        return run() if getattr(sys, "frozen", False) else 1
    if args.ssh_host_key:
        from btclone.ssh_host_key_helper import main as ssh_host_key

        prepare_external_program_runtime()
        return ssh_host_key(args.ssh_host_key)
    if args.verify_remotes:
        from btclone.config_verification import main as verify_configuration

        prepare_external_program_runtime()
        return verify_configuration(args.verify_remotes, True)
    if args.verify_configuration:
        from btclone.config_verification import main as verify_configuration

        prepare_external_program_runtime()
        return verify_configuration(args.verify_configuration)
    if args.config_password:
        from btclone.password_helper import main as password_helper

        prepare_external_program_runtime()
        return password_helper(args.config_password)
    return None


def _close_smoke(controller: Controller) -> None:
    """Package probes exit only after discovery releases the application worker."""
    if controller.busy:
        wx.CallLater(100, _close_smoke, controller)
    else:
        controller.desktop.exit()


def _show_startup_error(
    app: wx.App | None, translation: Translation, exc: Exception
) -> wx.App:
    """Keep localized startup failure presentation separate from resource cleanup."""
    if app is None:
        app = wx.App(False)
    issue = exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
    _ = translation.gettext
    show_error(
        None,
        _("Error"),
        issue_text(issue, _),
        _(
            "The application cannot start safely. No configuration or credentials have been changed."
        ),
        _("Details"),
    )
    return app
