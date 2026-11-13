"""Native mount table with stable selections and reviewable measured status."""

from collections.abc import Callable
from datetime import UTC, datetime

import wx

from btclone.domain.models import Issue
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountState,
    WriteStatus,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.mount_guidance import action_text
from btclone.ui.summary import Summary


def state_text(state: MountState, _: Callable[[str], str]) -> str:
    return {
        MountState.STOPPED: _("Stopped"),
        MountState.STARTING: _("Starting"),
        MountState.MOUNTED: _("Mounted"),
        MountState.DEGRADED: _("Degraded / unverified"),
        MountState.STOPPING: _("Stopping"),
        MountState.BLOCKED: _("Stop blocked / action required"),
        MountState.FAILED: _("Failed"),
        MountState.RECOVERING: _("Recovering / retry scheduled"),
        MountState.NEEDS_ACTION: _("Needs user action"),
    }[state]


def write_text(observation: MountObservation, _: Callable[[str], str]) -> str:
    """Keep measured uploads visible independently of native handle lifetime."""
    writes = observation.writes
    # An inactive profile has no live check, rather than a failed handle probe.
    if (
        observation.pid is None
        and (observation.state == MountState.STOPPED or observation.retained)
        and writes == WriteStatus()
    ):
        return _("Upload status will be checked when mounting.")
    if any(
        v is None
        for v in (
            writes.queued,
            writes.uploading,
            writes.failed,
            writes.active_transfers,
        )
    ):
        status = _("Write-back status unknown")
    else:
        status = _(
            "Queued: %(queued)s; uploading: %(uploading)s; failed: %(failed)s; active transfers: %(active)s"
        ) % {
            "queued": writes.queued,
            "uploading": writes.uploading,
            "failed": writes.failed,
            "active": writes.active_transfers,
        }
    if writes.cache_open is True:
        return status + " — " + _("Cache still in use; waiting for handles to close.")
    if writes.cache_open is None:
        return status + " — " + _("Safe unmount cannot be confirmed yet.")
    return status


def recovery_text(o: MountObservation, _: Callable[[str], str]) -> str:
    """Report current-session authority, never a persisted previous-session flag."""
    return (
        _("Automatic recovery is active for this mount.")
        if o.automatic
        else _("Automatic recovery is inactive for this mount.")
    )


def detail_text(
    profile: MountProfile, o: MountObservation, cache: str, _: Callable[[str], str]
) -> str:
    """Format nonsecret observations and the profile's isolated cache location."""
    message = (
        action_text(o, _)
        + "\n\n"
        + _(
            "Profile: %(name)s\nConfiguration UUID: %(config)s\nRemote UUID: %(remote)s\nMountpoint: %(target)s\nState: %(state)s\nObserved: %(time)s\nOwned process: %(pid)s\nAuthenticated control: %(rc)s\nPolling support: %(poll)s\n%(writes)s\nSafe diagnostic code: %(issue)s\nSuppressed diagnostic bytes: %(bytes)s"
        )
        % {
            "name": profile.name,
            "config": profile.config_id,
            "remote": profile.remote_id,
            "target": o.target or profile.target,
            "state": state_text(o.state, _),
            "time": o.checked_at or _("Unknown"),
            "pid": o.pid or _("None"),
            "rc": _("Available") if o.rc else _("Unavailable"),
            "poll": _("Supported")
            if o.polling is True
            else _("Unsupported or unknown"),
            "writes": write_text(o, _),
            "issue": o.issue.value,
            "bytes": o.suppressed_bytes,
        }
    )
    message += "\n" + _("VFS cache directory: %(path)s") % {"path": cache}
    message += "\n" + (
        _("Automatic recovery is saved as enabled for this profile.")
        if profile.automatic_recovery
        else _("Automatic recovery is saved as disabled for this profile.")
    )
    message += "\n" + recovery_text(o, _)
    message += "\n" + (
        _("Mount automatically when btClone starts with Windows: enabled.")
        if profile.automount
        else _("Mount automatically when btClone starts with Windows: disabled.")
    )
    if o.issue != Issue.NONE:
        message += "\n" + issue_text(o.issue, _)
    return (
        message
        + "\n"
        + _(
            "Desired mount: %(desired)s; automatic attempts used: %(attempts)s of 5; next retry (UTC): %(retry)s. A manager restart requires explicit review."
        )
        % {
            "desired": _("Unknown")
            if o.issue == Issue.STATE_STORAGE
            else _("Yes")
            if o.desired
            else _("No"),
            "attempts": o.retry_attempts,
            "retry": datetime.fromtimestamp(o.retry_at, UTC).isoformat(
                timespec="seconds"
            )
            if o.retry_at
            else _("None"),
        }
    )


def help_text(_: Callable[[str], str]) -> str:
    """Explain the implemented keyboard and cooperative stop contract."""
    return _(
        "Create a profile with Ctrl+M. Choose a free drive letter or a nonexistent folder; folders require fixed disk mode. VFS presets fill the actual settings. Close applications and files before unmounting; pending, failed, open or unknown cache state blocks normal stop. Rclone or Windows may still use cache files after an application closes a file. Status updates automatically after these handles close; upload counters remain visible. Force stop preserves caches and requires separate data-loss consent. Details shows the cache path and measured status. F5 / Ctrl+R refreshes status, Enter opens details, and Shift+F10 / Menu key opens row actions. Switching the active configuration or changing its protection requires stopped mounts. Exit asks before stopping active mounts."
    )


class MountsPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self._ = translation.gettext
        _ = self._
        self.rows: tuple[MountProfile, ...] = ()
        self.observations: dict[str, MountObservation] = {}
        layout = wx.BoxSizer(wx.VERTICAL)
        self.status = Summary(
            self,
            _(
                "Select a configuration and create a mount profile. WinFsp is required only for mounting. Stop active mounts before changing configurations."
            ),
        )
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 12)
        self.attention = Summary(self)
        layout.Add(self.attention, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        layout.Add(
            wx.StaticText(self, label=_("Mount &profiles")), 0, wx.LEFT | wx.RIGHT, 12
        )
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (caption, width) in enumerate(
            (
                (_("Name"), 160),
                (_("Remote"), 150),
                (_("Mountpoint"), 180),
                (_("Mode"), 110),
                (_("Status"), 180),
                (_("Write-back"), 330),
                (_("Autostart"), 100),
            )
        ):
            self.table.InsertColumn(i, caption, width=width)
        layout.Add(self.table, 1, wx.EXPAND | wx.ALL, 12)
        self.SetSizer(layout)

    def render_attention(self) -> None:
        """Make background faults discoverable without stealing focus or dialogs."""
        profile = self.selected()
        observation = self.observations.get(profile.profile_id) if profile else None
        message = (
            issue_text(observation.issue, self._)
            + "\n"
            + self._(
                "Use Mount > Resolve problem for instructions and recovery actions."
            )
            if observation and observation.issue != Issue.NONE
            else ""
        )
        if self.attention.text != message:
            self.attention.set_text(message)

    def selected(self) -> MountProfile | None:
        row = self.table.GetFirstSelected()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def render(
        self,
        profiles: tuple[MountProfile, ...],
        observations: tuple[MountObservation, ...],
        names: dict[str, str],
    ) -> None:
        previous = self.selected()
        # Update cells in place on polls: never steal focus or rebuild the list.
        same = profiles == self.rows and self.table.GetItemCount() == len(profiles)
        self.rows = profiles
        self.observations = {o.profile_id: o for o in observations}
        if not same:
            self.table.DeleteAllItems()
        for i, profile in enumerate(profiles):
            if not same:
                self.table.InsertItem(i, profile.name)
            observation = self.observations.get(
                profile.profile_id, MountObservation(profile.profile_id)
            )
            for column, value in enumerate(
                (
                    names.get(
                        profile.remote_id, self._("Unavailable in active configuration")
                    ),
                    observation.target or profile.target,
                    self._("Fixed disk")
                    if profile.mode.value == "fixed"
                    else self._("Network drive"),
                    state_text(observation.state, self._),
                    write_text(observation, self._),
                    self._("On") if profile.automount else self._("Off"),
                ),
                1,
            ):
                if not same or self.table.GetItemText(i, column) != value:
                    self.table.SetItem(i, column, value)
            if not same and previous and previous.profile_id == profile.profile_id:
                self.table.Select(i)
                self.table.Focus(i)
        self.render_attention()
