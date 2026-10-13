"""Explicit backup/protection/recovery actions, kept separate from source setup."""

from datetime import datetime
from typing import TYPE_CHECKING

import wx

from rclone_manager.domain.configuration import (
    ConfigBackup,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    CredentialReference,
)
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.ui.config_dialog import confirmation, mode_text, password_dialog
from rclone_manager.ui.dialogs import show_details

if TYPE_CHECKING:
    from rclone_manager.ui.config_controller import ConfigurationController


class ConfigurationBackupActions:
    def __init__(self, parent: ConfigurationController) -> None:
        self.parent = parent
        self.owner, self.service, self.transactions = (
            parent.owner,
            parent.service,
            parent.transactions,
        )
        self.view, self._ = parent.view, parent._

    def show(self) -> None:
        self.owner.submit(
            self.service.repository.backups, self.restore_choices, "configuration"
        )

    def choose_backup(
        self, backups: tuple[ConfigBackup, ...], caption: str
    ) -> ConfigBackup | None:
        if not backups:
            show_details(
                self.view, caption, self._("No retained manager backups are available.")
            )
            return None
        dialog = wx.SingleChoiceDialog(
            self.view,
            self._(
                "Choose a verified backup by timestamp, protection and config identity."
            ),
            caption,
            [
                f"{self.view.translation.time(datetime.fromisoformat(item.created_at))} | {mode_text(item.binding.observation.protection, self._)} | {item.binding.config_id} | {item.backup_id}"
                for item in backups
            ],
        )
        try:
            return (
                backups[dialog.GetSelection()]
                if dialog.ShowModal() == wx.ID_OK
                else None
            )
        finally:
            dialog.Destroy()

    def restore_choices(self, backups: tuple[ConfigBackup, ...]) -> None:
        binding = self.parent.current.binding
        if binding is None:
            return
        backups = tuple(
            item for item in backups if item.binding.config_id == binding.config_id
        )
        backup = self.choose_backup(backups, self._("Restore manager backup"))
        if backup is None:
            return
        mode = self.parent.mode_choice(backup.binding.observation.protection)
        if mode is None or not self.parent.shared_confirmation(
            self._("Restore configuration")
        ):
            return
        if (
            mode == ConfigProtectionMode.PLAINTEXT
            and not self.parent.plaintext_consent()
        ):
            return
        new_password = (
            password_dialog(self.view, self._, new=True)
            if mode == ConfigProtectionMode.ENCRYPTED
            and backup.binding.observation.protection == ConfigProtectionMode.PLAINTEXT
            else None
        )
        if (
            mode == ConfigProtectionMode.ENCRYPTED
            and backup.binding.observation.protection == ConfigProtectionMode.PLAINTEXT
            and new_password is None
        ):
            return
        password = None
        if backup.binding.observation.protection == ConfigProtectionMode.ENCRYPTED:
            dialog = wx.SingleChoiceDialog(
                self.view,
                self._(
                    "Choose saved credentials or explicitly register the backup's recovery password. The backup stays encrypted."
                ),
                self._("Encrypted backup recovery"),
                [
                    self._("Use saved password generation"),
                    self._("Register backup recovery password"),
                ],
            )
            try:
                if dialog.ShowModal() != wx.ID_OK:
                    return
                register = dialog.GetSelection() == 1
            finally:
                dialog.Destroy()
            if register:
                password = password_dialog(self.view, self._)
                if password is None:
                    return
        recovery = self.parent.current.state != ConfigState.READY

        def work() -> ConfigView:
            selected = backup
            source = self.transactions.backup_source(selected)
            if password is not None:
                selected = self.transactions.register_backup_password(
                    selected, password
                )
                source = self.transactions.backup_source(selected)
            return (
                self.transactions.recover_backup(selected, mode, new_password)
                if recovery
                else self.transactions.restore(source, mode, new_password)
            )

        self.owner.submit(work, self.parent.render, "configuration")

    def restore_file(self) -> None:
        path = self.parent.picker(self._("Restore configuration file"))
        if path:
            self.owner.submit(
                lambda: self.service.inspect(path, ConfigSourceMode.EXPLICIT_PATH),
                self.restore_preview,
                "configuration",
            )

    def restore_preview(self, preview: ConfigView) -> None:
        binding = preview.binding
        if binding is None:
            return
        mode = self.parent.mode_choice(binding.observation.protection)
        if mode is None or not self.parent.shared_confirmation(
            self._("Restore configuration")
        ):
            return
        if (
            mode == ConfigProtectionMode.PLAINTEXT
            and not self.parent.plaintext_consent()
        ):
            return
        password = (
            password_dialog(self.view, self._)
            if binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and not binding.credential
            else None
        )
        if (
            binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and not binding.credential
            and password is None
        ):
            return

        new_password = (
            password_dialog(self.view, self._, new=True)
            if mode == ConfigProtectionMode.ENCRYPTED
            and binding.observation.protection == ConfigProtectionMode.PLAINTEXT
            else None
        )
        if (
            mode == ConfigProtectionMode.ENCRYPTED
            and binding.observation.protection == ConfigProtectionMode.PLAINTEXT
            and new_password is None
        ):
            return

        def work() -> ConfigView:
            validated = self.service.validate_selection(binding, password).binding
            if validated is None:
                raise OperationError(Issue.CONFIG_INVALID)
            return self.transactions.restore(validated, mode, new_password)

        self.owner.submit(work, self.parent.render, "configuration")

    def retention(self) -> None:
        self.owner.submit(
            self.service.repository.backups, self.delete_choice, "configuration"
        )

    def delete_choice(self, backups: tuple[ConfigBackup, ...]) -> None:
        backup = self.choose_backup(backups, self._("Delete retained backup"))
        if backup and confirmation(
            self.view,
            self._("Delete backup"),
            self._(
                "Delete only manager backup %(path)s? This removes that recovery copy, preserves the live file and password generations, and does not guarantee secure erasure."
            )
            % {"path": backup.path},
        ):
            self.owner.submit(
                lambda: self.transactions.delete_backup(backup),
                lambda value: self.parent.reload(),
                "configuration",
            )

    def retire(self) -> None:
        self.owner.submit(
            lambda: tuple(
                reference
                for reference in self.service.repository.references()
                if not self.service.repository.reference_in_use(reference)
            ),
            self.retire_choice,
            "configuration",
        )

    def retire_choice(self, references: tuple[CredentialReference, ...]) -> None:
        if not references:
            show_details(
                self.view,
                self._("Retained password generations"),
                self._(
                    "Every retained generation is still required by a binding, backup or pending transaction. Nothing was deleted."
                ),
            )
            return
        dialog = wx.SingleChoiceDialog(
            self.view,
            self._(
                "Choose an unused application-owned generation. Do not retire a password needed for an external recovery copy."
            ),
            self._("Retire password generation"),
            [reference.service for reference in references],
        )
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            reference = references[dialog.GetSelection()]
        finally:
            dialog.Destroy()
        if confirmation(
            self.view,
            self._("Delete credential generation"),
            self._(
                "Delete %(reference)s from Windows Credential Manager? No active binding, manager backup or pending transaction may require it. External copies can still need this password; confirm you have retained their recovery password."
            )
            % {"reference": reference.service},
        ):
            self.owner.submit(
                lambda: self.transactions.retire_reference(reference),
                lambda value: self.parent.reload(),
                "configuration",
            )
