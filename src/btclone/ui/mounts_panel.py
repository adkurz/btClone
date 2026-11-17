"""Native mount table with stable selections and reviewable measured status."""

from collections.abc import Callable
from datetime import UTC, datetime

import wx
from babel.numbers import format_percent

from btclone.domain.models import Issue
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountState,
    UploadRetry,
    WriteStatus,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.mount_guidance import action_text, mount_issue_text
from btclone.ui.name_order import name_order
from btclone.ui.summary import Summary
from btclone.ui.transfer_metrics import byte_size


def state_text(o: MountObservation, _: Callable[[str], str]) -> str:
    if (
        o.pid is None
        and o.retained
        and o.issue == Issue.MOUNT_RECOVERY
        and o.state != MountState.RECOVERING
    ):
        return _("Unmounted (resume)")
    if o.state == MountState.MOUNTED and o.issue == Issue.NONE:
        if o.writes.retry == UploadRetry.WAITING:
            return _("Waiting to retry upload")
        if o.writes.retry == UploadRetry.UPLOADING:
            return _("Retrying upload")
    return {
        MountState.STOPPED: _("Stopped"),
        MountState.STARTING: _("Starting"),
        MountState.MOUNTED: _("Mounted"),
        MountState.DEGRADED: _("Degraded"),
        MountState.STOPPING: _("Stopping"),
        MountState.BLOCKED: _("Stop blocked"),
        MountState.FAILED: _("Failed"),
        MountState.RECOVERING: _("Recovering"),
        MountState.NEEDS_ACTION: _("Needs user action"),
    }[o.state]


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
    counters = (writes.queued, writes.uploading, writes.failed, writes.active_transfers)
    if all(value is None for value in counters):
        status = _("Write-back status unknown")
    else:
        status = _(
            "Queued: %(queued)s; uploading: %(uploading)s; failed: %(failed)s; active transfers: %(active)s"
        ) % {
            name: value if value is not None else _("Unknown")
            for name, value in zip(
                ("queued", "uploading", "failed", "active"), counters, strict=True
            )
        }
    if observation.pid is None:
        return _("Last measured before unmount: %(status)s") % {"status": status}
    if writes.cache_open is True:
        return status + " — " + _("Cache still in use; waiting for handles to close.")
    if writes.cache_open is None:
        return status + " — " + _("Cache handles could not be checked.")
    return status


def recovery_text(o: MountObservation, _: Callable[[str], str]) -> str:
    """Report current-session authority, never a persisted previous-session flag."""
    return (
        _("Automatic recovery is active for this mount.")
        if o.automatic
        else _("Automatic recovery is inactive for this mount.")
    )


def upload_text(o: MountObservation, _: Callable[[str], str], language: str) -> str:
    """Show measured upload progress and the current upload rate."""
    if o.pid is None:
        return _("None")
    writes = o.writes
    progress = writes.progress
    if progress is None:
        if (
            writes.queued == writes.uploading == 0
            and writes.active_transfers is not None
            and o.issue != Issue.MOUNT_UPLOAD_ACTIVE
        ):
            return _("None")
        return _("Unknown")
    percent = progress.percent
    if percent is not None:
        text = format_percent(percent / 100, format="0 %", locale=language)
    elif progress.bytes_done is not None:
        size = byte_size(progress.bytes_done, language)
        text = _("%(size)s uploaded") % {"size": size}
    else:
        text = _("Unknown")
    if progress.bytes_per_second is None:
        return text
    rate = _("%(size)s/s") % {"size": byte_size(progress.bytes_per_second, language)}
    return _("%(progress)s (%(rate)s)") % {"progress": text, "rate": rate}


def detail_text(
    profile: MountProfile,
    o: MountObservation,
    cache: str,
    _: Callable[[str], str],
    language: str = "en",
    *,
    status_pending: bool = False,
) -> str:
    """Format nonsecret observations and the profile's isolated cache location."""
    summary = action_text(o, _)
    if status_pending and o.issue != Issue.RC:
        pending = _(
            "The mount status check is still in progress. rclone may still be writing data or uploading files. Any status shown below comes from an earlier check."
        )
        summary = pending if o.issue == Issue.NONE else pending + "\n\n" + summary
    message = (
        summary
        + "\n\n"
        + _(
            "Profile: %(name)s\nConfiguration UUID: %(config)s\nRemote UUID: %(remote)s\nMountpoint: %(target)s\nState: %(state)s\nObserved: %(time)s\nOwned process: %(pid)s\nAuthenticated control: %(rc)s\nPolling support: %(poll)s\n%(writes)s\nSafe diagnostic code: %(issue)s\nSuppressed diagnostic bytes: %(bytes)s"
        )
        % {
            "name": profile.name,
            "config": profile.config_id,
            "remote": profile.remote_id,
            "target": o.target or profile.target,
            "state": state_text(o, _),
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
    message += "\n" + _("Upload progress: %(progress)s") % {
        "progress": upload_text(o, _, language),
    }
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
    if o.issue not in {Issue.NONE, Issue.RC}:
        message += "\n" + mount_issue_text(o.issue, _)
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
        "Create a profile with Ctrl+M. Choose a free drive letter or a nonexistent folder; folders require fixed disk mode. VFS presets fill the actual settings. Save and close files and applications before unmounting. Running uploads block unmounting. If write-back is pending, failed or unknown, btClone keeps the cache and offers recovery when you mount again. Force stop requires separate data-loss consent. Details shows the cache path and measured status. Enter opens details, and Shift+F10 / Menu key opens row actions. Switching the active configuration or changing its protection requires stopped mounts. Exit asks before stopping active mounts."
    )


class MountsPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self._ = translation.gettext
        self.language = translation.language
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
                (_("Upload progress"), self.FromDIP(190)),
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
            mount_issue_text(observation.issue, self._)
            + "\n"
            + self._(
                "Choose Resolve problem in the mount profile's context menu for instructions and recovery actions."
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
        profiles = tuple(sorted(profiles, key=lambda profile: name_order(profile.name)))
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
                    state_text(observation, self._),
                    write_text(observation, self._),
                    upload_text(observation, self._, self.language),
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
