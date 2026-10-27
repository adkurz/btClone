"""User-initiated maintenance with immutable offers and explicit rollback consent."""

from dataclasses import replace
from typing import TYPE_CHECKING

import wx

from btclone.application.dependency_maintenance import (
    DependencyMaintenance,
    MaintenanceOffer,
)
from btclone.domain.installation import Dependency, Progress, Stage
from btclone.domain.models import Assessment, Issue, OperationError
from btclone.infrastructure.maintenance_store import MaintenanceRecord
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class MaintenanceController:
    def __init__(
        self, owner: Controller, service: DependencyMaintenance | None
    ) -> None:
        self.owner, self.service, self._ = owner, service, owner._
        for key, handler in (
            ("maintenance", self.review),
            ("rollback", self.rollback),
            ("winfsp_maintenance", self.winfsp),
        ):
            owner.frame.Bind(wx.EVT_MENU, handler, id=owner.frame.actions[key])
        self.enable()

    def enable(self) -> None:
        available = not self.owner.busy and not self.owner.closing
        for key in ("maintenance", "rollback"):
            self.owner.frame.GetMenuBar().Enable(
                self.owner.frame.actions[key], available and self.service is not None
            )
        self.owner.frame.GetMenuBar().Enable(
            self.owner.frame.actions["winfsp_maintenance"], available
        )

    def review(self, event: wx.Event | None = None) -> None:
        service, owner = self.service, self.owner
        if service is None or (owner.busy and not owner.background) or owner.closing:
            return
        service.backend.cancel.clear()

        def publish(progress: Progress) -> None:
            if owner.installations:
                # Archive installation is not the maintenance commit: real
                # compatibility checks and executable selection still follow.
                if progress.stage == Stage.READY:
                    progress = replace(progress, stage=Stage.CHECKING)
                owner.installations.publish(progress)

        def restore_focus() -> None:
            if owner.view.IsShown():
                owner.view.rclone_list.SetFocus()

        def failed(issue: Issue) -> None:
            if owner.installations:
                owner.installations.active = False
                owner.installations.poll()
            # A failed final journal write may follow a committed selection.
            # Display the authoritative preference even on that failure path.
            actual = owner.service.settings.selected
            if actual is not None and owner.selected != actual:
                owner.selected_result(actual)
            restore_focus()

        def completed(assessment: Assessment) -> None:
            if owner.installations:
                owner.installations.active = False
                # Drain earlier progress before publishing the authoritative
                # selection; a queued CHECKING must not overwrite completion.
                owner.installations.poll()
                owner.installations.stage = Stage.READY
                owner.installations.enable()
            owner.selected_result(assessment)
            owner.frame.set_installation_status(
                self._(
                    "Rclone %(version)s is selected after compatibility checks. The previous version is retained for rollback."
                )
                % {"version": assessment.version}
            )
            restore_focus()

        def consent(offer: MaintenanceOffer) -> None:
            if confirmation(
                owner.frame,
                self._("Maintain app-assisted rclone"),
                self._(
                    "Install the reviewed rclone %(version)s in a separate directory and select it after compatibility checks?\n\nCurrent executable: %(old)s\nNew executable: %(new)s\nDownload: %(url)s\nSHA-256: %(hash)s\n\nStop all workloads first. The previous version remains available for explicit rollback. External configurations, caches, passwords and user-owned installations are preserved. No global PATH change is made."
                )
                % {
                    "version": offer.offer.artifact.version,
                    "old": offer.selected.path,
                    "new": offer.offer.destination,
                    "url": offer.offer.artifact.url,
                    "hash": offer.offer.artifact.sha256,
                },
            ):
                if owner.installations:
                    owner.installations.cancel.clear()
                    owner.installations.active = True
                    owner.installations.dependency = Dependency.RCLONE
                    owner.installations.stage = Stage.CHECKING
                publish(Progress(Dependency.RCLONE, Stage.CHECKING))

                def update() -> Assessment:
                    try:
                        return service.update(offer, publish)
                    except Exception as exc:
                        issue = (
                            exc.issue
                            if isinstance(exc, OperationError)
                            else Issue.UNEXPECTED
                        )
                        stage = (
                            Stage.UNKNOWN
                            if issue in {Issue.OUTCOME_UNKNOWN, Issue.CLEANUP}
                            else Stage.CANCELLED
                            if issue == Issue.CANCELLED
                            else Stage.FAILED
                        )
                        publish(Progress(Dependency.RCLONE, stage))
                        raise

                owner.submit(
                    update,
                    completed,
                    "installation",
                    failed=failed,
                )
                # Show can dispatch native timers: establish worker ownership
                # first, so the progress controller cannot infer completion.
                owner.open_installations()
                if (
                    owner.installations
                    and owner.installations.active
                    and not owner.closing
                ):
                    button = owner.view.buttons["cancel_install"]
                    if button.IsShown() and button.IsEnabled():
                        button.SetFocus()

        def work() -> MaintenanceOffer | None:
            try:
                return service.review()
            except OperationError as exc:
                if exc.issue != Issue.ALREADY_INSTALLED:
                    raise
                return None

        owner.submit(
            work,
            lambda offer: (
                consent(offer)
                if offer
                else show_details(
                    owner.frame,
                    self._("Rclone maintenance"),
                    self._(
                        "No newer approved update is available for the selected app-assisted installation, or this installation belongs to another owner. User-selected and package-manager installations must be updated by their owner. Recheck the installation or choose an existing executable explicitly."
                    ),
                )
            ),
            "installation_review",
        )

    def rollback(self, event: wx.Event | None = None) -> None:
        service, owner = self.service, self.owner
        if service is None or (owner.busy and not owner.background) or owner.closing:
            return
        service.backend.cancel.clear()

        def show(record: MaintenanceRecord | None) -> None:
            if record is None:
                show_details(
                    owner.frame,
                    self._("Rclone rollback"),
                    self._(
                        "No application-managed maintenance transaction is recorded."
                    ),
                )
            elif confirmation(
                owner.frame,
                self._("Rclone rollback"),
                self._(
                    "Select the previously verified executable %(path)s? Stop all workloads first. The executable and current configuration must still pass compatibility checks. Configuration contents, cloud files and credentials will not be rolled back."
                )
                % {"path": record.before.path},
            ):
                owner.submit(
                    lambda: service.rollback(confirmed=True),
                    owner.selected_result,
                    "selection",
                )

        owner.submit(service.store.load, show, "installation_review")

    def winfsp(self, event: wx.Event | None = None) -> None:
        show_details(
            self.owner.frame,
            self._("WinFsp maintenance"),
            self._(
                "WinFsp is a shared external driver. btClone does not overwrite or uninstall it. Stop all mounts and transfers and close applications using them before repairing or updating WinFsp through Windows Installed apps or its official installer. Preserve retained VFS caches. Use Help > WinFsp instructions for the official source. Review the publisher and installer prompt, allow only the requested installer to elevate, and restart Windows if requested. Then use Tools > Check again to verify the installed runtime. A detected runtime alone does not prove that mounting works."
            ),
        )
