"""Native mount problem review and destructive actions with explicit consent."""

from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountProfile
from btclone.ui.config_dialog import confirmation
from btclone.ui.mounts_panel import detail_text

if TYPE_CHECKING:
    from btclone.ui.mount_controller import MountController


class MountActions:
    """No worker I/O or consent shortcuts: dispatch only after the modal closes."""

    def __init__(self, parent: MountController) -> None:
        self.parent = parent

    def show(self, event: wx.Event | None = None) -> None:
        parent = self.parent
        profile = parent.view.selected()
        if profile is None or not parent.availability(profile)["resolve"]:
            return
        observation = parent.view.observations.get(
            profile.profile_id, MountObservation(profile.profile_id)
        )
        available = parent.availability(profile)
        status_pending = parent.status_check_pending(profile)
        can_retry_live = bool(observation.pid and observation.issue != Issue.NONE)
        _ = parent._
        focus = wx.Window.FindFocus()
        dialog = wx.Dialog(
            parent.owner.frame,
            title=_("Resolve mount problem"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        chosen = ""
        try:
            layout = wx.BoxSizer(wx.VERTICAL)
            layout.Add(
                wx.StaticText(dialog, label=_("Problem and required actions")),
                0,
                wx.ALL,
                12,
            )
            root = (
                Path(profile.cache_root)
                if profile.cache_root
                else parent.service.store.path.parent / "mount-cache"
            )
            details = detail_text(
                profile,
                observation,
                str(root / profile.config_id / profile.profile_id),
                _,
                parent.view.language,
                status_pending=status_pending,
            )
            if can_retry_live:
                details += "\n\n" + _(
                    "Recheck and reset attempts checks the running process immediately and resets the attempt counter. It pauses automatic recovery for this mount. To reactivate it, choose Mounts > Enable automatic recovery."
                )
            text = wx.TextCtrl(
                dialog, value=details, style=wx.TE_MULTILINE | wx.TE_READONLY
            )
            layout.Add(text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
            actions = [("check", _("Check &status"))]
            if can_retry_live:
                actions.append(("retry_live", _("Recheck and reset &attempts")))
            if observation.pid:
                actions.append(("stop", _("&Unmount safely...")))
            if available["force"]:
                actions.append(("force", _("Force s&top...")))
            if not observation.pid and not status_pending:
                if observation.retained:
                    actions.append(("force_remove", _("Force remo&ve profile...")))
                if parent.owner.frame.GetMenuBar().IsEnabled(
                    parent.owner.frame.actions["mount_edit"]
                ):
                    actions.append(("edit", _("&Edit profile...")))
            actions.extend(
                [
                    ("configuration", _("Con&figuration...")),
                    ("remotes", _("&Remotes")),
                    ("installations", _("&Installations...")),
                ]
            )
            buttons = wx.WrapSizer(wx.HORIZONTAL)
            for key, label in actions:
                button = wx.Button(dialog, label=label)
                if key != "force":
                    button.Enable(
                        available.get(key, True)
                        and (not parent.owner.busy or parent.owner.background)
                    )

                def choose(event: wx.Event, key: str = key) -> None:
                    nonlocal chosen
                    chosen = key
                    dialog.EndModal(wx.ID_OK)

                button.Bind(wx.EVT_BUTTON, choose)
                buttons.Add(button, 0, wx.ALL, 4)
            layout.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
            layout.Add(
                dialog.CreateButtonSizer(wx.CLOSE), 0, wx.ALIGN_RIGHT | wx.ALL, 12
            )
            dialog.SetSizer(layout)
            dialog.SetMinSize(dialog.FromDIP((540, 360)))
            dialog.SetSize(dialog.FromDIP((740, 540)))
            dialog.CentreOnParent()
            text.SetFocus()
            dialog.ShowModal()
        finally:
            dialog.Destroy()
            if focus and not focus.IsBeingDeleted():
                focus.SetFocus()
        if chosen:
            # Let the context menu finish restoring its focus before navigating
            # elsewhere. The deferred callback rechecks selection and authority.
            wx.CallAfter(self.run, chosen, profile_id=profile.profile_id)

    def run(self, action: str, *, profile_id: str = "") -> None:
        """Recheck current availability before invoking an existing workflow."""
        parent = self.parent
        current = parent.view.selected()
        if profile_id and (current is None or current.profile_id != profile_id):
            return
        parent.enable()
        if action in {"stop", "force", "edit"}:
            if parent.availability(current)[action]:
                parent.handlers[action](None)
        elif parent.owner.closing or (
            parent.owner.busy and not parent.owner.background
        ):
            return
        elif action == "retry_live":
            parent.retry_live(current)
        elif action == "force_remove":
            self.force_remove(current)
        elif action == "check":
            parent.reload()
        elif action == "configuration":
            if parent.owner.configuration:
                parent.owner.configuration.open()
                parent.owner.configuration.reload()
        elif action == "installations":
            parent.owner.open_installations()
        elif action == "remotes":
            self.show_remote(current)

    def show_remote(self, profile: MountProfile | None) -> None:
        if profile is None:
            return
        owner = self.parent.owner
        frame = owner.frame
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
        for index, remote in enumerate(frame.remotes.rows):
            frame.remotes.table.Select(index, False)
            if remote.remote_id == profile.remote_id:
                frame.remotes.table.Select(index)
                frame.remotes.table.Focus(index)
        frame.remotes.table.SetFocus()
        if owner.remotes:
            owner.remotes.enable()

    def force_remove(self, profile: MountProfile | None) -> None:
        parent = self.parent
        if profile is None or not parent.availability(profile)["resolve"]:
            return
        identity = profile.profile_id
        observation = parent.view.observations.get(identity)
        if observation is None or not observation.retained or observation.pid:
            return
        _ = parent._
        if not confirmation(
            parent.owner.frame,
            _("Force remove mount profile — risk of data loss"),
            _(
                'Permanently delete "%(profile)s" and all its local cache files? Changes that have not been uploaded will be lost. Existing cloud data is kept.'
            )
            % {"profile": profile.name},
        ):
            return

        def removed(_result: None) -> None:
            parent.view.status.set_text(
                _("Mount profile and its cache files were removed.")
            )
            parent.reload()

        parent.owner.submit(
            lambda: parent.service.force_remove(identity),
            removed,
            "mount",
            failed=parent.operation_failed,
        )

    def clear_cache(self, event: wx.Event | None = None) -> None:
        parent = self.parent
        profile = parent.view.selected()
        if profile is None or not parent.availability(profile)["clear_cache"]:
            return
        _ = parent._
        if not confirmation(
            parent.owner.frame,
            _("Delete mount cache — risk of data loss"),
            _(
                'Permanently delete all local cache files for "%(profile)s"? Any changes that have not been uploaded will be lost. You can mount this profile again with an empty cache.'
            )
            % {"profile": profile.name},
        ):
            return

        def deleted(_result: None) -> None:
            parent.view.status.set_text(_("Mount cache deleted."))
            parent.reload()

        parent.owner.submit(
            lambda: parent.service.clear_cache(profile.profile_id),
            deleted,
            "mount",
            failed=parent.operation_failed,
        )
