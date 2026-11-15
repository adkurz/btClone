"""Thin remote UI orchestration with shared keyboard/context/menu actions."""

from typing import TYPE_CHECKING

import wx

from btclone.application.remote_testing import test_connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.remote_graph import SINGLE_TARGET
from btclone.domain.remotes import ConnectionResult, ConnectionState, Remote
from btclone.ui.config_dialog import (
    configuration_status,
    confirmation,
    mode_text,
    source_text,
)
from btclone.ui.dialogs import show_details
from btclone.ui.remote_text import connection_status, connection_text
from btclone.ui.remote_trust import RemoteTrust
from btclone.ui.remote_workflows import RemoteWorkflows

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class RemoteController:
    def __init__(self, owner: Controller, service: RemoteService) -> None:
        self.owner, self.service, self.view, self._ = (
            owner,
            service,
            owner.frame.remotes,
            owner._,
        )
        self.workflows = RemoteWorkflows(self)
        self.trust = RemoteTrust(self)
        self.ready = False
        self.writable = False
        self.config_id = ""
        self.unavailable_selection: tuple[str, str] | None = None
        for key, handler in (
            ("create", self.workflows.create),
            ("details", self.workflows.details),
        ):
            self.view.buttons[key].Bind(wx.EVT_BUTTON, handler)
        self.handlers = {
            "remote_create": self.workflows.create,
            "remote_edit": self.workflows.edit,
            "remote_details": self.workflows.details,
            "remote_test": self.test,
            "remote_trust": self.trust.review,
            "remote_duplicate": lambda event: self.workflows.basic("duplicate"),
            "remote_rename": lambda event: self.workflows.basic("rename"),
            "remote_delete": lambda event: self.workflows.basic("delete"),
            "remote_refresh": self.refresh,
            "remote_authorize": self.workflows.advanced.reauthorize,
            "remote_dependencies": self.workflows.advanced.dependencies,
        }
        for key, handler in self.handlers.items():
            owner.frame.Bind(wx.EVT_MENU, handler, id=owner.frame.actions[key])
        table = self.view.table
        table.Bind(wx.EVT_LIST_ITEM_SELECTED, lambda event: self.enable())
        table.Bind(wx.EVT_LIST_ITEM_DESELECTED, lambda event: self.enable())
        table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.workflows.details)
        table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self.view.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.enable()

    def enable(self) -> None:
        for key, button in self.view.buttons.items():
            button.Enable(self.allowed("remote_" + key))
        for key in self.handlers:
            self.owner.frame.GetMenuBar().Enable(
                self.owner.frame.actions[key],
                self.allowed(key),
            )

    def allowed(self, action: str) -> bool:
        if action == "remote_trust":
            selected = self.view.selected()
            if selected is None or selected.backend not in SINGLE_TARGET | {"sftp"}:
                return False
        return (
            self.ready
            and not self.owner.busy
            and not self.owner.closing
            and (
                self.writable
                or action
                in {
                    "remote_details",
                    "remote_test",
                    "remote_refresh",
                    "remote_dependencies",
                }
            )
            and (
                action in {"remote_create", "remote_refresh"}
                or self.view.selected() is not None
            )
        )

    def configuration_changed(self, view: ConfigView) -> None:
        self.ready = view.state == ConfigState.READY and view.remote_rows is not None
        binding = None if view.is_preview else view.binding
        self.writable = bool(binding and binding.observation.writable)
        identity = binding.config_id if binding else ""
        if not self.ready or identity != self.config_id:
            previous = self.view.selected()
            if identity != self.config_id:
                self.unavailable_selection = None
            elif previous is not None:
                # Hide stale rows while retaining only their nonsecret identity.
                # A fresh same-source read may restore it without stealing focus.
                self.unavailable_selection = (identity, previous.remote_id)
            if self.ready:
                self.view.render(())
            elif view.is_preview or (
                binding is None and view.state == ConfigState.MISSING
            ):
                self.view.show_message(self._("No active configuration"))
            elif view.state == ConfigState.CHANGED:
                self.view.show_message(
                    self._("Configuration changed. Open Configuration.")
                )
            else:
                self.view.show_load_error()
        self.config_id = identity
        message = configuration_status(view, self._)
        if binding:
            message += "\n" + self._(
                "Source: %(source)s\nConfiguration: %(path)s\nConfiguration protection: %(protection)s"
            ) % {
                "source": source_text(binding.source, self._),
                "path": binding.path,
                "protection": mode_text(binding.observation.protection, self._),
            }
        if self.ready and not self.writable:
            message += "\n" + self._(
                "This configuration is read-only. Details, reload and remote tests remain available; configuration changes are disabled."
            )
        if self.view.status.text != message:
            self.view.status.set_text(message)
        self.enable()
        if self.ready:
            self.listed(view.remote_rows or ())
        elif self.owner.mounts:
            self.owner.mounts.render_current()

    def listed(self, remotes: tuple[Remote, ...]) -> None:
        was_empty = not self.view.rows
        self.view.render(remotes)
        if self.unavailable_selection is not None:
            config_id, remote_id = self.unavailable_selection
            self.unavailable_selection = None
            if config_id == self.config_id and self.view.selected() is None:
                for index, remote in enumerate(self.view.rows):
                    if remote.remote_id == remote_id:
                        self.view.table.Select(index)
                        self.view.table.Focus(index)
                        break
        if was_empty and remotes and self.view.selected() is None:
            table = self.view.table
            if wx.Window.FindFocus() == table:
                table.Select(0)
            table.Focus(0)
        self.enable()
        if self.owner.mounts:
            self.owner.mounts.render_current()

    def refresh(self, event: wx.Event | None = None) -> None:
        if configuration := self.owner.configuration:
            self.owner.submit(
                self.service.service.reload, configuration.render, "configuration"
            )

    def test(self, event: wx.Event | None = None) -> None:
        if not self.allowed("remote_test"):
            return
        remote = self.view.selected()
        if remote is None:
            return
        dialog = wx.TextEntryDialog(
            self.view,
            self._(
                "Directory to list without recursion (empty means remote root). For a local backend, enter an existing absolute directory."
            ),
            self._("Read-only remote test"),
        )
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            path = dialog.GetValue()
        finally:
            dialog.Destroy()
        if remote.backend == "ftp" and not confirmation(
            self.view,
            self._("FTP transport"),
            self._(
                "FTP can transmit backend credentials without encryption unless its TLS options are configured. Continue with this remote's explicitly chosen transport?"
            ),
        ):
            return
        self.owner.submit(
            lambda: test_connection(self.service, remote, path),
            self.tested,
            "configuration",
        )

    def tested(self, result: ConnectionResult) -> None:
        """Present one selectable result when the worker completes on the GUI thread."""
        self.view.tested(result)
        trust = result.state == ConnectionState.TRUST and self.allowed("remote_trust")
        requested = show_details(
            self.view,
            self._("Remote test result"),
            self._("Remote: %(name)s\nResult: %(result)s")
            % {
                "name": result.remote.name,
                "result": connection_status(result.state, self._),
            }
            + "\n\n"
            + connection_text(result.state, self._),
            **({"action": self._("Review SSH host key...")} if trust else {}),
        )
        self.view.table.SetFocus()
        if requested and trust:
            wx.CallAfter(self.trust.review, remote=result.remote)

    def key(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() == wx.WXK_F1:
            self.help()
            return
        focus = wx.Window.FindFocus()
        # Text editing keys remain owned by native editors, including diagnostics.
        if isinstance(focus, (wx.TextCtrl, wx.ComboBox)):
            event.Skip()
            return
        code = event.GetKeyCode()
        handler = None
        if event.ControlDown() and code in (ord("N"), ord("E"), ord("R")):
            handler = {
                ord("N"): self.workflows.create,
                ord("E"): self.workflows.edit,
                ord("R"): self.refresh,
            }[code]
        elif code == wx.WXK_F5:
            handler = self.refresh
        elif code == wx.WXK_F2 and not event.HasAnyModifiers():
            handler = self.handlers["remote_rename"]
        elif code == wx.WXK_DELETE:

            def handler(event: wx.Event) -> None:
                self.workflows.basic("delete")
        elif code == wx.WXK_MENU or (code == wx.WXK_F10 and event.ShiftDown()):
            handler = self.context
        if handler and self.ready and not self.owner.busy:
            handler(event)
        else:
            event.Skip()

    def help(self) -> None:
        show_details(
            self.view,
            self._("Remotes"),
            self._(
                "Ctrl+N: create remote\nCtrl+E: edit selected remote\nF2: rename selected remote\nF5 or Ctrl+R: reload configuration\nDelete: remove selected definition after confirmation\nShift+F10 or Menu key: contextual actions\nEnter: review selected remote details\nF1: this help\n\nRemote tests list one directory without recursion. Empty directories are valid. Configuration changes retain a backup with the same protection mode."
            ),
        )

    def context(self, event: wx.Event | None = None) -> None:
        table = self.view.table
        if (
            isinstance(event, wx.ContextMenuEvent)
            and event.GetPosition() != wx.DefaultPosition
        ):
            row, _ = table.HitTest(table.ScreenToClient(event.GetPosition()))
            current = table.GetFirstSelected()
            if current >= 0:
                table.Select(current, False)
            if row >= 0:
                table.Select(row)
                table.Focus(row)
        selected = self.view.selected()
        menu = wx.Menu()
        try:
            for key, caption in self.owner.frame.remote_captions.items():
                if selected is None and key not in {
                    "remote_create",
                    "remote_refresh",
                }:
                    continue
                if key == "remote_trust" and (
                    selected is None or selected.backend != "sftp"
                ):
                    continue
                item = menu.Append(wx.ID_ANY, caption)
                menu.Enable(
                    item.GetId(),
                    self.allowed(key),
                )
                menu.Bind(wx.EVT_MENU, self.handlers[key], id=item.GetId())
            table.PopupMenu(menu)
        finally:
            menu.Destroy()
            table.SetFocus()
