"""Deliver optional native balloons from measured mount transitions on the GUI thread."""

from time import monotonic
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue, NotificationMode
from btclone.domain.mounts import MountObservation, MountProfile, MountState
from btclone.ui.mount_guidance import mount_failure_text, mount_issue_text

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class MountNotifications:
    def __init__(self, owner: Controller) -> None:
        self.owner, self._ = owner, owner._
        self._mounted: dict[str, int] = {}
        self._issues: dict[str, Issue] = {}
        self._inspection_issue = Issue.NONE
        self._balloon_after: dict[tuple[str, str], float] = {}

    def observe(
        self,
        profiles: tuple[MountProfile, ...],
        observations: tuple[MountObservation, ...],
    ) -> None:
        self._inspection_issue = Issue.NONE
        names = {profile.profile_id: profile.name for profile in profiles}
        for identity in self._mounted.keys() - names.keys():
            del self._mounted[identity]
        for identity in self._issues.keys() - names.keys():
            del self._issues[identity]
        for key in tuple(self._balloon_after):
            if key[0] and key[0] not in names:
                del self._balloon_after[key]
        for observation in observations:
            if (name := names.get(observation.profile_id)) is not None:
                self.report(observation, name)

    def report(self, observation: MountObservation, name: str) -> None:
        """Consume each transition even in quiet mode or during the cooldown."""
        identity = observation.profile_id
        previous_pid = self._mounted.get(identity)
        pid = observation.pid
        mounted_pid = (
            pid
            if observation.ready and observation.state == MountState.MOUNTED
            else None
        )
        issue = observation.attention_issue
        previous_issue = self._issues.pop(identity, Issue.NONE)
        if observation.rc_grace_active:
            # Leave the transition unconsumed until another sample confirms it.
            return
        if issue != Issue.NONE:
            self._issues[identity] = issue
        if mounted_pid is not None:
            self._mounted[identity] = mounted_pid
        elif previous_pid != pid:
            self._mounted.pop(identity, None)

        if issue != Issue.NONE:
            if issue != previous_issue:
                self.problem(
                    issue,
                    name,
                    profile_id=identity,
                    detail=mount_failure_text(observation, self._),
                )
        elif self.owner.service.settings.notifications == NotificationMode.ALL:
            if mounted_pid is not None and mounted_pid != previous_pid:
                self._balloon(self._("Mount ready"), name, profile_id=identity)
            elif (
                previous_pid is not None
                and pid is None
                and observation.state == MountState.STOPPED
                and not observation.ready
                and not observation.retained
            ):
                self._balloon(
                    self._("Mount safely unmounted"), name, profile_id=identity
                )

    def inspection_failed(self, issue: Issue) -> None:
        """Report a failed status read once until the error changes or clears."""
        if issue != self._inspection_issue:
            self._inspection_issue = issue
            self.problem(issue)

    def session_stopped(self, message: str) -> None:
        """Announce completed automatic unmounts when shutdown needs a retry."""
        if self.owner.service.settings.notifications == NotificationMode.ALL:
            self._balloon(self._("Mount safely unmounted"), message)

    def problem(
        self, issue: Issue, name: str = "", *, profile_id: str = "", detail: str = ""
    ) -> None:
        if issue in {Issue.NONE, Issue.CANCELLED}:
            return
        if self.owner.service.settings.notifications == NotificationMode.QUIET:
            return
        message = detail or mount_issue_text(issue, self._)
        if name:
            message = f"{name}\n{message}"
        self._balloon(
            self._("Mount problem"),
            message,
            profile_id=profile_id,
            flags=wx.ICON_WARNING,
        )

    def _balloon(
        self,
        title: str,
        message: str,
        *,
        profile_id: str = "",
        flags: int = wx.ICON_INFORMATION,
    ) -> None:
        tray = self.owner.desktop.tray
        now = monotonic()
        # A login batch can report several profiles with the same title at once.
        key = (profile_id, title)
        if tray.installed and now >= self._balloon_after.get(key, 0.0):
            self._balloon_after[key] = now + 30
            # The Windows balloon body holds 255 UTF-16 code units.
            text = message.encode("utf-16-le")[: 255 * 2].decode(
                "utf-16-le", errors="ignore"
            )
            tray.ShowBalloon(title, text, flags=flags)
