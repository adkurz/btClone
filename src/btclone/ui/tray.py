"""Native notification-area menu backed by the same guarded main-window actions."""

from typing import TYPE_CHECKING

import wx
import wx.adv

from btclone.domain.mounts import MountObservation
from btclone.ui.mounts_panel import state_text

if TYPE_CHECKING:
    from btclone.ui.desktop import DesktopIntegration


class TrayIcon(wx.adv.TaskBarIcon):
    def __init__(self, desktop: DesktopIntegration) -> None:
        super().__init__()
        self.desktop = desktop
        self.tooltip = ""
        self.icon = wx.ArtProvider.GetIcon(wx.ART_HARDDISK, wx.ART_OTHER, (16, 16))
        self.installed = bool(self.IsAvailable() and self.SetIcon(self.icon, "btClone"))
        # Default activation (including keyboard activation) must not require a
        # mouse double-click. Keep both paths on the same guarded restore action.
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_UP, lambda event: desktop.restore())
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_DCLICK, lambda event: desktop.restore())

    def update(self) -> None:
        """Observed counts only; no notifications or focus changes on polling."""
        owner = self.desktop.owner
        observations = tuple(owner.frame.mounts.observations.values())
        _ = owner._
        message = _(
            "btClone — verified mounts: %(ready)s; need attention: %(attention)s"
        ) % {
            "ready": sum(o.ready for o in observations),
            "attention": sum(o.issue.value != "none" for o in observations),
        }
        if self.installed and self.tooltip != message:
            self.installed = bool(self.SetIcon(self.icon, message))
            self.tooltip = message
            if not self.installed:
                # A lost icon must never leave the application unreachable.
                owner.frame.Show()

    def CreatePopupMenu(self) -> wx.Menu:
        desktop, owner = self.desktop, self.desktop.owner
        _ = owner._
        menu = wx.Menu()
        for label, handler in (
            (_("&Show btClone"), desktop.restore),
            (_("&Activity"), lambda: desktop.show_page(owner.frame.activity)),
            (_("&Preferences..."), lambda: desktop.open_preferences()),
        ):
            item = menu.Append(wx.ID_ANY, label)
            menu.Bind(
                wx.EVT_MENU,
                lambda event, call=handler: wx.CallAfter(call),
                id=item.GetId(),
            )
        mounts = owner.mounts
        if mounts and mounts.availability(None).get("cancel_stop"):
            cancel = mounts.stop_cancel
            cancel_unmount = mounts.cancel_unmount
            item = menu.Append(wx.ID_ANY, owner.frame.mount_captions["cancel_stop"])
            menu.Bind(
                wx.EVT_MENU,
                lambda event: wx.CallAfter(cancel_unmount, expected=cancel),
                id=item.GetId(),
            )
        for profile in owner.frame.mounts.rows:
            submenu = wx.Menu()
            observation = owner.frame.mounts.observations.get(
                profile.profile_id, MountObservation(profile.profile_id)
            )
            label = (
                profile.name.replace("&", "&&")
                + " — "
                + state_text(observation.state, _)
            )
            menu.AppendSubMenu(submenu, label)
            for action in ("start", "stop", "remount", "details"):
                item = submenu.Append(
                    wx.ID_ANY, owner.frame.mount_captions[action].split("\t")[0]
                )
                # This is a snapshot for presentation. Dispatch resolves by UUID
                # and repeats the main menu's current availability check.
                available = bool(
                    owner.mounts and owner.mounts.availability(profile)[action]
                )
                submenu.Enable(item.GetId(), available)
                submenu.Bind(
                    wx.EVT_MENU,
                    lambda event, identity=profile.profile_id, key=action: wx.CallAfter(
                        desktop.mount_action, identity, key
                    ),
                    id=item.GetId(),
                )
        menu.AppendSeparator()
        item = menu.Append(wx.ID_ANY, _("E&xit application"))
        menu.Bind(
            wx.EVT_MENU, lambda event: wx.CallAfter(desktop.exit), id=item.GetId()
        )
        return menu

    def dispose(self) -> None:
        self.RemoveIcon()
        self.Destroy()
