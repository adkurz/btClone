"""Native action dialogs for the configuration summary."""

from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Issue, OperationError
from btclone.ui.config_backup_actions import ConfigurationBackupActions
from btclone.ui.config_dialog import (
    confirmation,
    mode_text,
    password_dialog,
    saved_cleanup_warning,
)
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
        self.recovery_panels = (self.owner.frame.remotes, self.owner.frame.transfers)
        for panel in self.recovery_panels:
            panel.configuration_action.Bind(
                wx.EVT_BUTTON,
                lambda event, entry=panel: self.open_recovery(entry.table),
            )

    def open_recovery(self, fallback: wx.ListCtrl) -> None:
        if self.owner.closing:
            return
        if self.parent.rclone_ready():
            self.parent.enable()
            self.view.open(fallback=fallback)
        else:
            self.owner.open_installations(fallback=fallback)

    def update_recovery_entries(self, rclone_ready: bool) -> None:
        remotes = self.owner.remotes
        blocked = not rclone_ready or not remotes or not remotes.ready
        label = (
            self._("Open &configuration...")
            if rclone_ready
            else self._("Open &installations...")
        )
        for panel, controller in zip(
            self.recovery_panels, (remotes, self.owner.transfers), strict=True
        ):
            button = panel.configuration_action
            if button.GetLabel() != label:
                button.SetLabel(label)
            visible = blocked and controller is not None
            if button.IsShown() != visible:
                if not visible and wx.Window.FindFocus() == button:
                    panel.table.SetFocus()
                button.Show(visible)
                button.GetParent().Layout()

    def select_source(self, event: wx.Event | None = None) -> None:
        options = (
            (self._("Use rclone's default file"), self.parent.default),
            (self._("Choose an existing file..."), self.parent.choose),
            (self._("Create a new file..."), self.parent.create),
            (self._("Import a file as a private copy..."), self.parent.import_copy),
        )
        dialog = wx.SingleChoiceDialog(
            self.view,
            self._("Choose how to open or create a configuration file."),
            self.view.buttons["source"].GetLabelText().removesuffix("..."),
            [label for label, _handler in options],
        )
        dialog.SetSelection(0)
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            _label, handler = options[dialog.GetSelection()]
        finally:
            dialog.Destroy()
        handler()

    def recover(self, event: wx.Event | None = None) -> None:
        view = self.parent.current
        binding = view.binding
        if view.state == ConfigState.RECOVERY:
            self.reconcile()
        elif binding and view.is_preview:
            self.parent.accept(view)
        elif binding and view.state == ConfigState.LOCKED:
            self.register()
        elif binding and view.state == ConfigState.CHANGED:
            if binding.source == ConfigSourceMode.RCLONE_DEFAULT:
                self.parent.default(cwd=Path(binding.cwd))
            else:
                self.owner.submit(
                    lambda: self.service.inspect(
                        Path(binding.path), binding.source, Path(binding.cwd)
                    ),
                    self.parent.accept,
                    "configuration",
                )
        elif binding and view.state in {ConfigState.MISSING, ConfigState.INVALID}:
            self.backup_actions.show()

    def review(self, event: wx.Event | None = None) -> None:
        binding = self.parent.current.binding
        can_save = (
            self.view.buttons["reload"].IsEnabled()
            and self.parent.current.state == ConfigState.READY
            and not self.parent.current.is_preview
            and binding is not None
            and binding.observation.writable
        )
        if show_details(
            self.view,
            self._("Technical details"),
            self.view.details_text,
            action=self._("Rewrite configuration file...") if can_save else None,
        ) and self.parent.shared_confirmation(self._("Rewrite configuration file")):
            self.save()

    def encryption_menu(self, event: wx.Event | None = None) -> None:
        view = self.parent.current
        binding = view.binding
        ready = (
            binding is not None
            and view.state == ConfigState.READY
            and not view.is_preview
            and self.view.buttons["reload"].IsEnabled()
        )
        encrypted = bool(
            binding and binding.observation.protection == ConfigProtectionMode.ENCRYPTED
        )
        can_change = self.service.protection_available
        entries = (
            (
                (self._("Change password..."), self.rotate, can_change),
                (self._("Show saved password..."), self.reveal, True),
                (self._("Remove encryption..."), self.decrypt, can_change),
            )
            if encrypted
            else ((self._("Encrypt file..."), self.encrypt, can_change),)
        )
        menu = wx.Menu()
        try:
            for caption, handler, enabled in (
                *(entries if ready else ()),
                (
                    self._("Manage old saved passwords..."),
                    self.backup_actions.retire,
                    True,
                ),
            ):
                item = menu.Append(wx.ID_ANY, caption)
                menu.Enable(item.GetId(), enabled)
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
                lambda result: show_details(
                    self.view,
                    self._("Export completed"),
                    self._(
                        "Verified %(mode)s export at %(path)s. The active configuration is unchanged."
                    )
                    % {"mode": mode_text(mode, self._), "path": str(path)}
                    + (
                        "\n\n" + saved_cleanup_warning(self._)
                        if result.cleanup_failed
                        else ""
                    ),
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
                    "Save your changes and close every file and application using the mounts. Stop all mounts before changing protection or the password? If a mount still needs write-back recovery after stopping, the configuration change is deferred. Automatic recovery will be paused. If only some mounts stop, they remain stopped for manual review."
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
                "Reveal this configuration's unlock password in a selectable field? Store it securely for recovery; ordinary diagnostics exclude it."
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
