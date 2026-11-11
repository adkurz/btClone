"""Accessible review of an explicitly selected local token command."""

from typing import TYPE_CHECKING

import wx

from btclone.application.webdav_command import (
    WebdavCommandOffer,
    inspect_command,
    set_command_trust,
)
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.remote_controller import RemoteController


class WebdavCommandActions:
    def __init__(self, controller: RemoteController) -> None:
        self.controller = controller

    def review(self, event: wx.Event | None = None) -> None:
        controller = self.controller
        remote = controller.view.selected()
        if remote is not None and controller.allowed("remote_webdav_command"):
            controller.owner.submit(
                lambda: inspect_command(controller.service, remote),
                lambda offer: wx.CallAfter(self.confirm, offer),
                "configuration",
            )

    def confirm(self, offer: WebdavCommandOffer) -> None:
        controller = self.controller
        _ = controller._
        title = _("WebDAV token command")
        if not offer.command:
            show_details(
                controller.view, title, _("This remote has no local token command.")
            )
            return
        details = _(
            "Remote: %(remote)s\nConfiguration: %(path)s\nWorking directory: %(cwd)s"
        ) % {"remote": offer.remote.name, "path": offer.path, "cwd": offer.cwd}
        details += "\n\n" + _(
            "Rclone can run this command with your Windows account during connection tests, mounts and transfers, including automatic runs. Allow it only if you recognize the command and trust what it runs."
        )
        details += "\n\n" + _("Command: %(command)s") % {"command": offer.command}
        action = _("&Revoke permission") if offer.trusted else _("&Allow this command")
        if show_details(controller.view, title, details, action=action):
            controller.owner.submit(
                lambda: set_command_trust(
                    controller.service, offer, allow=not offer.trusted
                ),
                lambda result: show_details(
                    controller.view,
                    title,
                    _("Permission revoked for future starts.")
                    if offer.trusted
                    else _("Command approved. You can now retry the operation."),
                ),
                "configuration",
            )
