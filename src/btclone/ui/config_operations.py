"""Explicit backup/protection/recovery actions, kept separate from source setup."""

from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Issue, OperationError
from btclone.ui.config_backup_actions import ConfigurationBackupActions
from btclone.ui.config_dialog import confirmation, mode_text, password_dialog
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.config_controller import ConfigurationController


class ConfigurationOperations:
    def __init__(self, parent: ConfigurationController) -> None:
        self.parent = parent
        self.owner, self.service, self.transactions = (
            parent.owner,
            parent.service,
            parent.transactions,
        )
        self.view, self._ = parent.view, parent._
        self.backup_actions = ConfigurationBackupActions(parent)

    def menu(self) -> None:
        menu = wx.Menu()
        binding = self.parent.current.binding
        ready = self.parent.current.state == ConfigState.READY
        available = not self.owner.busy and not self.owner.closing
        encrypted = bool(
            binding and binding.observation.protection == ConfigProtectionMode.ENCRYPTED
        )
        entries = (
            (
                self._("Use reviewed configuration..."),
                lambda: self.parent.accept(self.parent.current),
                bool(binding),
            ),
            (self._("Review source details"), self.parent.review, True),
            (
                self._("Save through rclone"),
                self.save,
                ready and bool(binding and binding.observation.writable),
            ),
            (self._("Create mode-preserving backup"), self.backup, ready),
            (self._("Export configuration..."), self.export, ready),
            (
                self._("Restore manager backup..."),
                self.backup_actions.show,
                bool(binding),
            ),
            (
                self._("Restore configuration file..."),
                self.backup_actions.restore_file,
                ready,
            ),
            (
                self._("Enable configuration encryption..."),
                self.encrypt,
                ready and not encrypted and self.service.protection_available,
            ),
            (
                self._("Remove configuration encryption..."),
                self.decrypt,
                ready and encrypted and self.service.protection_available,
            ),
            (
                self._("Rotate configuration password..."),
                self.rotate,
                ready and encrypted and self.service.protection_available,
            ),
            (
                self._("Register or recover existing password..."),
                self.register,
                bool(binding) and encrypted,
            ),
            (self._("Reveal recovery password..."), self.reveal, ready and encrypted),
            (
                self._("Reconcile interrupted transaction"),
                self.reconcile,
                bool(binding) or self.parent.current.state == ConfigState.RECOVERY,
            ),
            (self._("Manage retained backups..."), self.backup_actions.retention, True),
            (
                self._("Retire unused password generation..."),
                self.backup_actions.retire,
                True,
            ),
        )
        try:
            for caption, handler, enabled in entries:
                item = menu.Append(wx.ID_ANY, caption)
                menu.Enable(item.GetId(), available and enabled)
                menu.Bind(
                    wx.EVT_MENU,
                    lambda event, handler=handler: handler(),
                    id=item.GetId(),
                )
            self.view.PopupMenu(menu)
        finally:
            menu.Destroy()

    def save(self) -> None:
        if self.parent.current.binding:
            self.owner.submit(
                self.transactions.save, self.parent.render, "configuration"
            )

    def backup(self) -> None:
        self.owner.submit(
            self.transactions.backup,
            lambda backup: show_details(
                self.view,
                self._("Backup created"),
                self._(
                    "Verified %(mode)s backup at %(path)s. Keep its required password; this file is excluded from diagnostics."
                )
                % {
                    "mode": mode_text(backup.binding.observation.protection, self._),
                    "path": backup.path,
                },
            ),
            "configuration",
        )

    def export(self) -> None:
        binding = self.parent.current.binding
        if binding is None:
            return
        mode = self.parent.mode_choice(binding.observation.protection)
        if (
            mode is None
            or mode == ConfigProtectionMode.PLAINTEXT
            and not self.parent.plaintext_consent()
        ):
            return
        password = (
            password_dialog(self.view, self._, new=True)
            if mode == ConfigProtectionMode.ENCRYPTED
            and binding.observation.protection == ConfigProtectionMode.PLAINTEXT
            else None
        )
        if (
            mode == ConfigProtectionMode.ENCRYPTED
            and binding.observation.protection == ConfigProtectionMode.PLAINTEXT
            and password is None
        ):
            return
        path = self.parent.picker(
            self._("Export configuration (new file only)"), save=True
        )
        if path:
            self.owner.submit(
                lambda: self.transactions.export(path, mode, password),
                lambda value: show_details(
                    self.view,
                    self._("Export completed"),
                    self._(
                        "Verified %(mode)s export at %(path)s. The active configuration is unchanged."
                    )
                    % {"mode": mode_text(mode, self._), "path": str(path)},
                ),
                "configuration",
            )

    def change(self, mode: ConfigProtectionMode, *, rotation: bool = False) -> None:
        mounts = self.owner.mounts
        stop_consent = False
        if mounts and mounts.service.active():
            if not confirmation(
                self.view,
                self._("Stop mounts for configuration change"),
                self._(
                    "Save your changes and close every file and application using the mounts. Stop all mounts safely before changing protection or the password? Pending, failed or unknown writes block the change. Automatic recovery will be paused. If only some mounts stop, they remain stopped for manual review."
                ),
            ):
                return
            stop_consent = True
            restart = confirmation(
                self.view,
                self._("Restart mounts after configuration change"),
                self._(
                    "After a successful change, restart the stopped profiles using the newly verified protection mode? Failed or interrupted changes leave them stopped. Successful restarts apply each profile's saved automatic recovery setting."
                ),
            )
        else:
            restart = False
        if not self.parent.shared_confirmation(
            self._("Rotate configuration password")
            if rotation
            else self._("Change configuration protection")
        ):
            return
        if (
            mode == ConfigProtectionMode.PLAINTEXT
            and not self.parent.plaintext_consent()
        ):
            return
        password = (
            password_dialog(self.view, self._, new=True)
            if mode == ConfigProtectionMode.ENCRYPTED
            else None
        )
        if mode == ConfigProtectionMode.ENCRYPTED and password is None:
            return

        def work() -> ConfigView:
            if mounts:
                from btclone.application.mount_maintenance import change_configuration

                view, _observations = change_configuration(
                    mounts.service,
                    lambda: self.transactions.change_protection(mode, password),
                    restart=restart,
                    quiesce=stop_consent,
                )
                return view
            return self.transactions.change_protection(mode, password)

        def completed(view: ConfigView) -> None:
            self.parent.render(view)
            if mounts:
                mounts.loaded = False
                mounts.next_poll = 0

        self.owner.submit(
            work,
            completed,
            "configuration",
            failed=mounts.start_failed if mounts else None,
        )

    def encrypt(self) -> None:
        self.change(ConfigProtectionMode.ENCRYPTED)

    def decrypt(self) -> None:
        self.change(ConfigProtectionMode.PLAINTEXT)

    def rotate(self) -> None:
        self.change(ConfigProtectionMode.ENCRYPTED, rotation=True)

    def register(self) -> None:
        binding = self.parent.current.binding
        if binding is None or not confirmation(
            self.view,
            self._("Register existing password"),
            self._(
                "Register the existing password for %(path)s? Its bytes and protection remain unchanged. A new immutable Windows credential generation is validated before replacing the active reference; earlier recovery passwords are retained."
            )
            % {"path": binding.path},
        ):
            return
        password = password_dialog(self.view, self._)
        if password is None:
            return

        def work() -> ConfigView:
            preview = self.service.inspect(
                Path(binding.path), binding.source, Path(binding.cwd)
            )
            if preview.binding is None:
                raise OperationError(Issue.CONFIG_INVALID)
            return self.service.accept(preview.binding, password)

        self.owner.submit(work, self.parent.render, "configuration")

    def reveal(self) -> None:
        binding = self.parent.current.binding
        if binding is None or binding.credential is None:
            return
        if confirmation(
            self.view,
            self._("Reveal recovery password"),
            self._(
                "Reveal this configuration's unlock password in a selectable field? It can be spoken by a screen reader or seen by another person. Store it securely for recovery; ordinary diagnostics exclude it."
            ),
        ):
            self.owner.submit(
                lambda: self.service.secrets.retrieve(binding.credential),
                lambda password: show_details(
                    self.view, self._("Recovery password"), password
                ),
                "configuration",
            )

    def reconcile(self) -> None:
        if confirmation(
            self.view,
            self._("Reconcile configuration"),
            self._(
                "Validate the retained transaction against current bytes? Reconciliation never repeats a write or restores stale data. Unknown or damaged bytes remain blocked until an explicitly chosen verified backup is restored."
            ),
        ):
            self.owner.submit(
                self.transactions.reconcile, self.parent.render, "configuration"
            )
