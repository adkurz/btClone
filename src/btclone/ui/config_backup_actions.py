"""Explicit backup/protection/recovery actions, kept separate from source setup."""

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import (
    ConfigBackup,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    CredentialReference,
)
from btclone.domain.models import Issue, OperationError, State
from btclone.ui.config_dialog import confirmation, mode_text, password_dialog
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.config_controller import ConfigurationController


class ConfigurationBackupActions:
    def __init__(self, parent: ConfigurationController) -> None:
        self.parent = parent
        self.owner, self.service, self.transactions = (
            parent.owner,
            parent.service,
            parent.transactions,
        )
        self.view, self._ = parent.view, parent._

    def show(self, event: wx.Event | None = None) -> None:
        self.owner.submit(self.service.repository.backups, self.manage, "configuration")

    def manage(self, backups: tuple[ConfigBackup, ...]) -> None:
        view = self.parent.current
        binding = view.binding if not view.is_preview else None
        selected = self.owner.selected
        available = bool(selected and selected.state == State.READY)
        ready = available and binding is not None and view.state == ConfigState.READY
        dialog = wx.Dialog(
            self.view,
            title=self._("Configuration backups"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        try:
            margin = dialog.FromDIP(12)
            layout = wx.BoxSizer(wx.VERTICAL)
            layout.Add(
                wx.StaticText(dialog, label=self._("Saved &backups")),
                0,
                wx.ALL,
                margin,
            )
            choices = wx.ListBox(
                dialog,
                choices=[
                    f"{self.view.translation.time(datetime.fromisoformat(item.created_at))} | "
                    f"{Path(item.binding.path).name} | "
                    f"{mode_text(item.binding.observation.protection, self._)} | "
                    f"{item.binding.config_id} | {item.backup_id}"
                    for item in backups
                ],
                style=wx.LB_SINGLE | wx.LB_HSCROLL,
            )
            layout.Add(choices, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
            hint = (
                self._("Only backups of the active configuration can be restored here.")
                if backups
                else self._("No retained manager backups are available.")
            )
            layout.Add(wx.StaticText(dialog, label=hint), 0, wx.ALL, margin)
            layout.Add(
                wx.StaticText(
                    dialog,
                    label=self._(
                        "The newest 100 backups are kept. Older backups are deleted automatically."
                    ),
                ),
                0,
                wx.LEFT | wx.RIGHT | wx.BOTTOM,
                margin,
            )
            restore = wx.Button(
                dialog, wx.ID_REVERT, self._("&Restore selected backup...")
            )
            delete = wx.Button(
                dialog, wx.ID_DELETE, self._("&Delete selected backup...")
            )
            for buttons in (
                (
                    wx.Button(dialog, wx.ID_NEW, self._("&Create backup")),
                    restore,
                    delete,
                ),
                (
                    wx.Button(
                        dialog, wx.ID_OPEN, self._("Restore from another &file...")
                    ),
                    wx.Button(dialog, wx.ID_SAVEAS, self._("Export a co&py...")),
                ),
            ):
                row = wx.BoxSizer(wx.HORIZONTAL)
                for button in buttons:
                    row.Add(button, 0, wx.RIGHT, dialog.FromDIP(8))
                    button.Bind(
                        wx.EVT_BUTTON,
                        lambda event: dialog.EndModal(event.GetId()),
                    )
                    button.Enable(ready)
                layout.Add(row, 0, wx.ALL, margin)

            def selection_changed(event: wx.Event | None = None) -> None:
                index = choices.GetSelection()
                delete.Enable(
                    index != wx.NOT_FOUND and view.state != ConfigState.RECOVERY
                )
                restore.Enable(
                    available
                    and binding is not None
                    and index != wx.NOT_FOUND
                    and backups[index].binding.config_id == binding.config_id
                )

            if backups:
                index = next(
                    (
                        i
                        for i, item in enumerate(backups)
                        if binding and item.binding.config_id == binding.config_id
                    ),
                    0,
                )
                choices.SetSelection(index)
            choices.Bind(wx.EVT_LISTBOX, selection_changed)
            selection_changed()
            layout.Add(
                dialog.CreateButtonSizer(wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, margin
            )
            dialog.SetSizerAndFit(layout)
            dialog.SetMinSize(dialog.GetSize())
            width, height = dialog.FromDIP((760, 390))
            minimum = dialog.GetMinSize()
            dialog.SetSize((max(width, minimum.width), max(height, minimum.height)))
            dialog.CentreOnParent()
            choices.SetFocus()
            action = dialog.ShowModal()
            index = choices.GetSelection()
        finally:
            dialog.Destroy()

        if action == wx.ID_NEW:
            self.parent.operations.backup()
        elif action == wx.ID_SAVEAS:
            self.parent.operations.export()
        elif action == wx.ID_OPEN:
            self.restore_file()
        elif index != wx.NOT_FOUND:
            if action == wx.ID_REVERT:
                self.restore_backup(backups[index])
            elif action == wx.ID_DELETE:
                self.delete_backup(backups[index])

    def restore_backup(self, backup: ConfigBackup) -> None:
        binding = self.parent.current.binding
        if binding is None or backup.binding.config_id != binding.config_id:
            return
        mode = self.parent.mode_choice(backup.binding.observation.protection)
        if mode is None or not self.parent.shared_confirmation(
            self._("Restore configuration"), restore=True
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
            self._("Restore configuration"), restore=True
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

    def delete_backup(self, backup: ConfigBackup) -> None:
        if confirmation(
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
