"""Thin native orchestration; all config/credential/filesystem work uses the worker."""

from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Issue, OperationError, State
from btclone.ui.config_dialog import (
    ConfigurationDialog,
    confirmation,
    password_dialog,
    source_text,
)
from btclone.ui.config_location import ConfigurationLocation
from btclone.ui.config_operations import ConfigurationOperations
from btclone.ui.config_work import ConfigurationWorkActions
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class ConfigurationController:
    def __init__(self, owner: Controller, service: ConfigBindingService) -> None:
        self.owner, self.service = owner, service
        self.transactions = ConfigTransactions(service)
        self.view = ConfigurationDialog(owner.frame, owner.frame.translation)
        self._ = owner._
        self.current = ConfigView(None, ConfigState.MISSING)
        self.location = ConfigurationLocation(self)
        self.startup_setup_pending = True
        self.create_path: Path | None = None
        self.create_cwd: Path | None = None
        self.operations = ConfigurationOperations(self)
        self.work_files = ConfigurationWorkActions(self)
        for key, handler in (
            ("source", self.operations.select_source),
            ("reload", self.reload),
            ("backups", self.operations.backup_actions.show),
            ("encryption", self.operations.encryption_menu),
            ("details", self.operations.review),
            ("work_files", self.work_files.show),
        ):
            self.view.buttons[key].Bind(wx.EVT_BUTTON, handler)
        self.view.recovery.Bind(wx.EVT_BUTTON, self.operations.recover)
        reload_id = self.view.buttons["reload"].GetId()
        self.view.Bind(wx.EVT_MENU, self.reload, id=reload_id)
        self.view.SetAcceleratorTable(
            wx.AcceleratorTable(
                [
                    (wx.ACCEL_NORMAL, wx.WXK_F5, reload_id),
                    (wx.ACCEL_CTRL, ord("R"), reload_id),
                ]
            )
        )
        owner.frame.Bind(
            wx.EVT_MENU, self.open, id=owner.frame.actions["configuration"]
        )

    def open(self, event: wx.Event | None = None) -> None:
        self.enable()
        self.view.open()

    def rclone_ready(self) -> bool:
        return bool(self.owner.selected and self.owner.selected.state == State.READY)

    def dependency_changed(self) -> None:
        self.service.executable = self.owner.selected
        self.enable()
        if self.rclone_ready():
            self.owner.submit(
                lambda: self.service.reload(startup=True),
                self._dependency_reloaded,
                "configuration",
                failed=lambda issue: self._initial_load_failed(),
            )
        else:
            self._initial_load_failed()

    def _initial_load_failed(self) -> None:
        if self.owner.remotes and not self.owner.remotes.ready:
            self.owner.frame.remotes.show_load_error()

    def _dependency_reloaded(self, view: ConfigView) -> None:
        self.render(view)
        if not self.startup_setup_pending or not self.owner.started:
            return
        self.startup_setup_pending = False
        if (
            (view.binding is not None and not view.is_preview)
            or self.owner.desktop.login
            or not self.owner.frame.IsShown()
            or self.owner.frame.IsIconized()
            or self.view.IsShown()
            or any(
                isinstance(window, wx.Dialog) and window.IsModal()
                for window in wx.GetTopLevelWindows()
            )
        ):
            return
        if self.owner.view.IsShown():
            self.owner.view.Close()
        self.open()

    def enable(self) -> None:
        idle = not self.owner.busy and not self.owner.closing
        ready = self.rclone_ready()
        available = idle and ready
        self.view.buttons["source"].Enable(available)
        self.view.buttons["reload"].Enable(available)
        self.view.buttons["backups"].Enable(idle)
        self.view.buttons["work_files"].Enable(idle)
        self.view.buttons["encryption"].Enable(idle)
        self.view.buttons["details"].Enable(idle and bool(self.view.details_text))
        self.view.recovery.Enable(available)
        self.location.enable()
        self.operations.update_recovery_entries(ready)

    def render(self, view: ConfigView) -> None:
        self.current = view
        extra = ""
        if view.binding and view.binding.location_context:
            extra += (
                "\n"
                + self._("Approved location inputs (unset variables are absent):")
                + "\n"
                + "\n".join(
                    f"{key}={value}" for key, value in view.binding.location_context
                )
            )
        if not self.service.protection_available:
            extra += "\n" + self._(
                "The selected rclone has no verified protection-change commands. Only unchanged protection is available; select a compatible executable for conversion."
            )
        self.location.render(view)
        self.view.render(view, extra)
        self.owner.frame.set_overview_status("configuration", self.view.status.text)
        if self.owner.remotes:
            self.owner.remotes.configuration_changed(view)
        if hasattr(self.owner, "transfers") and self.owner.transfers:
            self.owner.transfers.selection_changed()
        self.enable()
        if hasattr(self.owner, "desktop"):
            self.owner.desktop.configuration_loaded(view)

    def reload(self, event: wx.Event | None = None) -> None:
        self.owner.submit(self.service.reload, self.render, "configuration")

    def default(
        self, event: wx.Event | None = None, *, cwd: Path | None = None
    ) -> None:
        cwd = cwd or Path.cwd()

        def work() -> ConfigView:
            path = self.service.discover(cwd)
            try:
                return self.service.inspect(path, ConfigSourceMode.RCLONE_DEFAULT, cwd)
            except OperationError as exc:
                if exc.issue != Issue.CONFIG_MISSING:
                    raise
                return ConfigView(None, ConfigState.MISSING, discovered_path=str(path))

        def complete(view: ConfigView) -> None:
            if view.binding is None:
                self.create_path, self.create_cwd = Path(view.discovered_path), cwd
                if confirmation(
                    self.view,
                    self._("Create configuration"),
                    self._(
                        "No file exists at %(path)s. Create a new configuration there? A previously missing active file must be recovered instead."
                    )
                    % {"path": view.discovered_path},
                ):
                    self.create(default=True)
                return
            self.accept(view)

        self.owner.submit(work, complete, "configuration")

    def picker(self, title: str, *, save: bool = False) -> Path | None:
        dialog = wx.FileDialog(
            self.view,
            title,
            wildcard=self._("Configuration files (*.conf)|*.conf|All files (*.*)|*.*"),
            style=wx.FD_SAVE if save else wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        try:
            return Path(dialog.GetPath()) if dialog.ShowModal() == wx.ID_OK else None
        finally:
            dialog.Destroy()

    def choose(self, event: wx.Event | None = None) -> None:
        path = self.picker(self._("Choose existing configuration"))
        if path:
            self.owner.submit(
                lambda: self.service.inspect(path, ConfigSourceMode.EXPLICIT_PATH),
                self.accept,
                "configuration",
            )

    def use_consent(self, binding: ConfigBinding) -> bool:
        message = self._(
            "Use %(source)s at %(path)s in place? Opening preserves its bytes and permissions. Later edits and token refreshes affect this same file and other clients using it. Relative references use %(cwd)s. Source switching retains earlier identities, backups and passwords."
        ) % {
            "source": source_text(binding.source, self._),
            "path": binding.path,
            "cwd": binding.cwd,
        }
        if binding.location_context:
            message += (
                "\n\n"
                + self._("Approved location inputs (unset variables are absent):")
                + "\n"
                + "\n".join(f"{key}={value}" for key, value in binding.location_context)
            )
        if binding.observation.protection == ConfigProtectionMode.PLAINTEXT:
            message += "\n\n" + self._(
                "This unencrypted file can expose backend passwords, tokens and crypt keys. Accept this protection mode explicitly; no unlock credential will be created."
            )
        else:
            message += "\n\n" + self._(
                "Its existing password is preserved. Register it in Windows Credential Manager only with your consent; keep a recovery password separately."
            )
        return confirmation(self.view, self._("Use this configuration"), message)

    def accept(self, preview: ConfigView) -> None:
        binding = preview.binding
        if binding is None or not self.use_consent(binding):
            return
        password = (
            password_dialog(self.view, self._)
            if binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and binding.credential is None
            else None
        )
        if (
            binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and binding.credential is None
            and password is None
        ):
            return
        self.owner.submit(
            lambda: self.service.accept(binding, password), self.render, "configuration"
        )

    def mode_choice(
        self, current: ConfigProtectionMode | None = None
    ) -> ConfigProtectionMode | None:
        modes = (
            (ConfigProtectionMode.ENCRYPTED, ConfigProtectionMode.PLAINTEXT)
            if self.service.protection_available
            else (current or ConfigProtectionMode.PLAINTEXT,)
        )
        if not self.service.protection_available:
            show_details(
                self.view,
                self._("Configuration protection"),
                self._(
                    "The selected rclone has no verified protection-change commands. Only unchanged protection is available; select a compatible executable for conversion."
                ),
            )
        dialog = wx.SingleChoiceDialog(
            self.view,
            self._(
                "Choose the destination protection. Existing imports and exports keep their mode by default."
            ),
            self._("Configuration protection"),
            [
                self._("Encrypted (recommended)")
                if mode == ConfigProtectionMode.ENCRYPTED
                else self._("Unencrypted")
                for mode in modes
            ],
        )
        dialog.SetSelection(modes.index(current) if current in modes else 0)
        try:
            return (
                modes[dialog.GetSelection()] if dialog.ShowModal() == wx.ID_OK else None
            )
        finally:
            dialog.Destroy()

    def create(self, event: wx.Event | None = None, *, default: bool = False) -> None:
        destination = self.create_path if default else None
        source = (
            ConfigSourceMode.RCLONE_DEFAULT
            if default
            else ConfigSourceMode.MANAGED_PRIVATE
        )
        # Never recreate a missing previously registered path as an empty config.
        if (
            default
            and self.current.binding
            and self.current.binding.path == str(destination)
        ):
            self.owner.error(Issue.CONFIG_RECOVERY)
            return
        if not default:
            dialog = wx.SingleChoiceDialog(
                self.view,
                self._(
                    "Choose where to create a new file. Existing files are never overwritten."
                ),
                self._("Create configuration"),
                [self._("Private configuration"), self._("Selected file")],
            )
            try:
                if dialog.ShowModal() != wx.ID_OK:
                    return
                if dialog.GetSelection() == 1:
                    source = ConfigSourceMode.EXPLICIT_PATH
                    destination = self.picker(
                        self._("Create configuration file"), save=True
                    )
                    if destination is None:
                        return
            finally:
                dialog.Destroy()
        mode = self.mode_choice()
        if mode is None:
            return
        if mode == ConfigProtectionMode.PLAINTEXT and not self.plaintext_consent():
            return
        password = (
            password_dialog(self.view, self._, new=True)
            if mode == ConfigProtectionMode.ENCRYPTED
            else None
        )
        if mode == ConfigProtectionMode.ENCRYPTED and password is None:
            return
        cwd = (
            self.create_cwd if default else destination.parent if destination else None
        )
        self.owner.submit(
            lambda: self.transactions.create(destination, source, mode, password, cwd),
            self.render,
            "configuration",
        )

    def plaintext_consent(self) -> bool:
        return confirmation(
            self.view,
            self._("Unencrypted sensitive file"),
            self._(
                "The destination will contain backend secrets without configuration encryption. Restrictive permissions limit access but do not encrypt it. Earlier plaintext copies and backups remain sensitive. Continue?"
            ),
        )

    def import_copy(self, event: wx.Event | None = None) -> None:
        path = self.picker(self._("Import a private copy"))
        if path:
            self.owner.submit(
                lambda: self.service.inspect(path, ConfigSourceMode.EXPLICIT_PATH),
                self.import_preview,
                "configuration",
            )

    def import_preview(self, preview: ConfigView) -> None:
        binding = preview.binding
        if binding is None:
            return
        mode = self.mode_choice(binding.observation.protection)
        if mode is None or not confirmation(
            self.view,
            self._("Import a private copy"),
            self._(
                "Copy %(path)s into an independent private configuration? The original remains unchanged; relative references keep the source working directory."
            )
            % {"path": binding.path},
        ):
            return
        if mode == ConfigProtectionMode.PLAINTEXT and not self.plaintext_consent():
            return
        old_password = (
            password_dialog(self.view, self._)
            if binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and not binding.credential
            else None
        )
        if (
            binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and not binding.credential
            and old_password is None
        ):
            return
        new_password = (
            password_dialog(self.view, self._, new=True)
            if mode == ConfigProtectionMode.ENCRYPTED
            and mode != binding.observation.protection
            else None
        )
        if (
            mode == ConfigProtectionMode.ENCRYPTED
            and mode != binding.observation.protection
            and new_password is None
        ):
            return

        def work() -> ConfigView:
            validated = self.service.validate_selection(binding, old_password).binding
            if validated is None:
                raise OperationError(Issue.CONFIG_INVALID)
            return self.transactions.import_copy(validated, mode, new_password)

        self.owner.submit(work, self.render, "configuration")

    def shared_confirmation(self, caption: str, *, restore: bool = False) -> bool:
        binding = self.current.binding
        return bool(
            binding
            and confirmation(
                self.view,
                caption,
                (
                    self._(
                        "Replace the entire contents of %(path)s with the selected configuration?"
                    )
                    if restore
                    else self._("Change %(path)s?")
                )
                % {"path": binding.path}
                + "\n\n"
                + (
                    self._(
                        "Stop all independent editors and rclone token writers until completion. The manager will preserve the current file if available and reject observable conflicts. This also affects other clients; keep the required recovery passwords. Confirm a quiet write window."
                    )
                    if restore
                    else self._(
                        "Stop all independent editors and rclone token writers until completion. BtClone backs up the file before rclone rewrites it. On Windows the replacement can inherit broader access permissions from its folder. This also affects other clients. Keep the required recovery passwords."
                    )
                )
                + "\n\n"
                + self._(
                    "Enabling encryption does not encrypt earlier plaintext copies or backups. Deletion cannot guarantee secure erasure."
                ),
            )
        )
