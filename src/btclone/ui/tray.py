"""Native notification-area status and guarded main-window actions."""

from math import isfinite
from typing import TYPE_CHECKING

import wx
import wx.adv

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, UploadProgress, WriteStatus
from btclone.domain.transfer_queue import QueueSnapshot, QueueState
from btclone.infrastructure.localization import Translation
from btclone.ui.mounts_panel import state_text, upload_progress_text

if TYPE_CHECKING:
    from btclone.ui.desktop import DesktopIntegration


def _combined_upload_progress(uploads: tuple[WriteStatus, ...]) -> UploadProgress:
    done: int | None = 0
    total: int | None = 0
    rate: float | None = 0.0
    for writes in uploads:
        progress = writes.progress
        if progress is None:
            return UploadProgress(None)
        done = (
            done + progress.bytes_done
            if done is not None and progress.bytes_done is not None
            else None
        )
        total = (
            total + progress.total_bytes
            if total is not None and progress.total_bytes is not None
            else None
        )
        rate = (
            rate + progress.bytes_per_second
            if rate is not None and progress.bytes_per_second is not None
            else None
        )
    return UploadProgress(
        None,
        done,
        total,
        bytes_per_second=rate if rate is not None and isfinite(rate) else None,
    )


def tooltip_text(
    observations: tuple[MountObservation, ...],
    translation: Translation,
    version: str | None,
    queue: QueueSnapshot | None = None,
    direct_count: int = 0,
) -> str:
    """Summarize measured status without exposing mount or file names."""
    _ = translation.gettext
    lines = [
        _("%(application)s – Mounted: %(count)s")
        % {
            "application": f"btClone {version}" if version else "btClone",
            "count": sum(o.ready for o in observations),
        }
    ]
    attention = sum(o.attention_issue != Issue.NONE for o in observations)
    if attention:
        lines.append(_("Mounts needing attention: %(count)s") % {"count": attention})
    if queue and (queue.entries or queue.paused or direct_count):
        if queue.restored:
            lines.append(_("Manual jobs paused after restart"))
        elif queue.paused:
            lines.append(_("Queue paused"))
        lines.append(
            _("Queue: %(active)d active, %(waiting)d waiting")
            % {
                "active": len(queue.active_entries) + direct_count,
                "waiting": sum(e.state == QueueState.WAITING for e in queue.entries),
            }
        )
    uploads = tuple(
        o.writes
        for o in observations
        if o.pid is not None and o.writes.has_active_upload
    )
    if uploads:
        progress = upload_progress_text(
            _combined_upload_progress(uploads), _, translation.language
        )
        lines.append(_("Uploading: %(progress)s") % {"progress": progress})
    return "\n".join(lines)


class TrayIcon(wx.adv.TaskBarIcon):
    def __init__(self, desktop: DesktopIntegration) -> None:
        super().__init__()
        self.desktop = desktop
        self.tooltip = self._tooltip_text()
        self.icon = wx.ArtProvider.GetIcon(wx.ART_HARDDISK, wx.ART_OTHER, (16, 16))
        self.installed = self._install()
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.update, self.timer)
        if self.installed:
            self.timer.Start(1000)
        # Default activation (including keyboard activation) must not require a
        # mouse double-click. Keep both paths on the same guarded restore action.
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_UP, lambda event: desktop.restore())
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_DCLICK, lambda event: desktop.restore())

    def _install(self) -> bool:
        # Windows 11 can prepend the original tooltip to the current UI Automation
        # name. Register an empty tooltip and immediately update the same icon.
        if not self.IsAvailable() or not self.SetIcon(self.icon, ""):
            return False
        if not self.SetIcon(self.icon, self.tooltip):
            self.RemoveIcon()
            return False
        return True

    def _tooltip_text(self) -> str:
        frame = self.desktop.owner.frame
        return tooltip_text(
            tuple(frame.mounts.observations.values()),
            frame.translation,
            frame.version,
            frame.transfer_queue.snapshot,
            frame.transfer_queue.direct_count,
        )

    def update(self, event: wx.TimerEvent) -> None:
        """Read the current UI snapshot independently of the worker poll."""
        if not self.installed:
            return
        message = self._tooltip_text()
        if self.tooltip != message:
            self.installed = bool(self.SetIcon(self.icon, message))
            self.tooltip = message
            if not self.installed:
                # A lost icon must never leave the application unreachable.
                self.timer.Stop()
                self.desktop.owner.frame.Show()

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
        if transfers := getattr(owner, "transfers", None):
            queue = transfers.queue
            pause = not queue.view.snapshot.paused
            show = menu.Append(wx.ID_ANY, _("Show &queue"))
            menu.Bind(
                wx.EVT_MENU,
                lambda event: wx.CallAfter(desktop.show_page, queue.view),
                id=show.GetId(),
            )
            toggle = menu.Append(
                wx.ID_ANY, _("Pause queue") if pause else _("Resume queue")
            )
            toggle.Enable(queue.available() and queue.view.pause.IsEnabled())
            menu.Bind(
                wx.EVT_MENU,
                lambda event: wx.CallAfter(queue.change, "pause", enabled=pause),
                id=toggle.GetId(),
            )
            if queue.view.snapshot.restored:
                stop = menu.Append(wx.ID_ANY, _("Pause all jobs"))
                stop.Enable(queue.available() and queue.view.pause_all.IsEnabled())
                menu.Bind(
                    wx.EVT_MENU,
                    lambda event: wx.CallAfter(queue.change, "pause", enabled=True),
                    id=stop.GetId(),
                )
        mounts = owner.mounts
        if mounts:
            if mounts.availability(None).get("cancel_stop"):
                cancel = mounts.stop_cancel
                cancel_unmount = mounts.cancel_unmount
                item = menu.Append(wx.ID_ANY, mounts.captions["cancel_stop"])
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
                    profile.name.replace("&", "&&") + " — " + state_text(observation, _)
                )
                menu.AppendSubMenu(submenu, label)
                # Dispatch resolves the profile by UUID and checks availability again.
                available = mounts.availability(profile)
                for action in ("start", "stop", "remount", "details", "force"):
                    item = submenu.Append(wx.ID_ANY, mounts.captions[action])
                    item.Enable(available[action])
                    submenu.Bind(
                        wx.EVT_MENU,
                        lambda event, identity=profile.profile_id, key=action: (
                            wx.CallAfter(desktop.mount_action, identity, key)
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
        self.timer.Stop()
        self.RemoveIcon()
        self.Destroy()
