"""Production composition root and scoped no-GUI helper dispatch."""

import argparse
import os
import threading
from pathlib import Path

import wx

from btclone.application.configurations import ConfigBindingService
from btclone.application.dependency_maintenance import DependencyMaintenance
from btclone.application.installations import InstallationService
from btclone.application.mounts import MountService
from btclone.application.scheduling import Scheduler
from btclone.application.services import PreferencesService
from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, Language, OperationError
from btclone.infrastructure.activity import activity_logger, history, record
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.dependency_installer import DependencyInstaller
from btclone.infrastructure.frozen_runtime import (
    prepare_external_program_runtime,
)
from btclone.infrastructure.installation_files import InstallationFiles
from btclone.infrastructure.installation_store import InstallationStore
from btclone.infrastructure.instance import SingleInstance
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.logon import logon_identity
from btclone.infrastructure.paths import (
    prepare_directory,
    private_config_directory,
    state_directory,
)
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.startup import WindowsLoginStartup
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
        help="Apply saved login automount preferences once",
    )
    parser.add_argument("--verify-installer", help=argparse.SUPPRESS)
    parser.add_argument("--launch-installer", nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--config-password", nargs=6, help=argparse.SUPPRESS)
    parser.add_argument("--verify-configuration", help=argparse.SUPPRESS)
    parser.add_argument("--verify-remotes", help=argparse.SUPPRESS)
    parser.add_argument(
        "--smoke-seconds",
        type=int,
        default=0,
        help="Close after real discovery, for packaging verification",
    )
    parser.add_argument(
        "--language",
        choices=("en", "de"),
        help="Temporary language override for verification",
    )
    args = parser.parse_args()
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
    if args.verify_installer:
        from btclone.trust_helper import main as verify_installer

        prepare_external_program_runtime()
        return verify_installer(args.verify_installer)
    if args.launch_installer:
        from btclone.msi_helper import main as launch_installer

        prepare_external_program_runtime()
        return launch_installer(*args.launch_installer)
    if os.name != "nt":
        parser.error("Windows is required")
    cancel = threading.Event()
    instance = None
    logger = None
    translation = Translation(Language.SYSTEM)
    app = None
    try:
        prepare_external_program_runtime()
        directory = args.state_dir or state_directory()
        prepare_directory(directory)
        instance = SingleInstance(directory)
        if not instance.primary:
            if args.login:
                return 0
            if not instance.activate():
                raise OperationError(Issue.ACTIVATION)
            return 0
        store = SqliteSettings(directory)
        installations = InstallationStore(directory)
        probe = WindowsDependencies(cancel, installations)
        install_cancel = threading.Event()
        installer = DependencyInstaller(
            installations,
            WindowsDependencies(install_cancel, installations),
            InstallationFiles(directory),
            install_cancel,
        )
        service = PreferencesService(store, probe)
        translation = Translation(
            Language(args.language) if args.language else service.settings.language
        )
        logger = activity_logger(directory)
        events = history(directory)
        events += (record(logger, "startup"),)
        if translation.catalog_failed:
            events += (record(logger, "catalog"),)
        configurations = ConfigBindingService(
            ConfigRepository(directory),
            WindowsCredentialStore(),
            cancel,
            directory / "private-configurations"
            if args.state_dir and directory != state_directory()
            else private_config_directory(),
        )
        mounts = MountService(configurations)
        transfers = TransferService(configurations)
        login_key = ""
        if args.login:
            try:
                login_key = logon_identity(cancel)
            except OperationError:
                # Missing logon evidence disables that trigger, not the GUI,
                # ordinary schedules, plaintext operation or safe supervision.
                events += (record(logger, "login", Issue.LOGIN_STARTUP),)
        scheduler = Scheduler(transfers, login_key=login_key)
        mounts.transfer_workloads = transfers.active
        app = wx.App(False)
        app.SetAppName("btClone")
        app.SetAppDisplayName("btClone")
        wx_locale = wx.Locale(
            wx.LANGUAGE_GERMAN if translation.language == "de" else wx.LANGUAGE_ENGLISH
        )
        frame = MainFrame(translation, service.settings.language)
        controller = Controller(
            frame,
            service,
            logger,
            cancel,
            events,
            InstallationService(installer),
            install_cancel,
            configurations,
            mounts,
            WindowsLoginStartup(directory),
            args.login,
            transfers,
            scheduler,
            DependencyMaintenance(installer, service, configurations),
        )
        instance.listen(
            lambda: wx.CallAfter(frame.activate) if not controller.closing else None
        )
        if not (args.login and controller.desktop.tray.installed):
            frame.Show()
        controller.start()
        if args.smoke_seconds:

            def close_smoke() -> None:
                if controller.busy:
                    wx.CallLater(100, close_smoke)
                else:
                    controller.desktop.exit()

            wx.CallLater(max(args.smoke_seconds, 1) * 1000, close_smoke)
        app.MainLoop()
        # Keep wx.Locale alive until all native controls have been destroyed.
        del wx_locale
        return 0
    except Exception as exc:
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
        return 1
    finally:
        cancel.set()
        if instance:
            instance.close()
        if logger:
            for handler in logger.handlers:
                handler.close()
