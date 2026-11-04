"""Present the confirmed source and explicit, non-mutating location actions."""

from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import ConfigView
from btclone.domain.models import Issue
from btclone.infrastructure.config_location import open_configuration_folder
from btclone.ui.dialogs import show_error

if TYPE_CHECKING:
    from btclone.ui.config_controller import ConfigurationController


class ConfigurationLocation:
    """Keep candidate paths out of the active title, field and clipboard."""

    def __init__(self, parent: ConfigurationController) -> None:
        self.parent = parent
        self.path = ""
        parent.view.buttons["copy_path"].Bind(wx.EVT_BUTTON, self.copy_path)
        parent.view.buttons["open_folder"].Bind(wx.EVT_BUTTON, self.open_folder)

    def render(self, view: ConfigView) -> None:
        """Display only an adopted binding; readiness does not change its identity."""
        self.path = view.binding.path if view.binding and not view.is_preview else ""
        parent = self.parent
        if parent.view.active_path.GetValue() != self.path:
            parent.view.active_path.ChangeValue(self.path)
        title = (
            parent._("btClone — %(name)s") % {"name": Path(self.path).name}
            if self.path
            else parent._("btClone")
        )
        if parent.owner.frame.GetTitle() != title:
            parent.owner.frame.SetTitle(title)

    def available(self) -> bool:
        return bool(self.path) and not (
            self.parent.owner.busy or self.parent.owner.closing
        )

    def enable(self) -> None:
        for key in ("copy_path", "open_folder"):
            self.parent.view.buttons[key].Enable(self.available())

    def copy_path(self, event: wx.Event | None = None) -> None:
        """Copy only the displayed absolute path through the native GUI clipboard."""
        if not self.available():
            return
        copied = False
        if wx.TheClipboard.Open():
            try:
                copied = wx.TheClipboard.SetData(wx.TextDataObject(self.path))
                if copied:
                    copied = wx.TheClipboard.Flush()
            finally:
                wx.TheClipboard.Close()
        if not copied:
            self.error(
                self.parent._("The configuration path could not be copied."),
                self.parent._("Copy the path from the read-only field, or try again."),
            )

    def open_folder(self, event: wx.Event | None = None) -> None:
        if self.available():
            path = self.path
            self.parent.owner.submit(
                lambda: open_configuration_folder(path), self.opened, "configuration"
            )

    def opened(self, issue: Issue) -> None:
        if issue != Issue.NONE:
            self.error(
                self.parent._("The configuration folder could not be opened."),
                self.parent._(
                    "Check that the folder exists and that you can access it, then try again."
                ),
            )

    def error(self, summary: str, details: str) -> None:
        _ = self.parent._
        show_error(
            self.parent.view,
            _("Configuration location"),
            summary,
            details,
            _("Details"),
        )
