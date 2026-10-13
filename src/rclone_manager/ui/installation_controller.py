"""Bounded latest-progress mailbox; every widget update stays on the GUI thread."""

import queue
import threading
from typing import TYPE_CHECKING

import wx
from babel.numbers import format_decimal

from rclone_manager.application.installations import InstallationService
from rclone_manager.domain.installation import (
    Dependency,
    InstallResult,
    Offer,
    Progress,
    Stage,
)
from rclone_manager.domain.models import Discovery, Issue, OperationError, State
from rclone_manager.ui.installation_dialog import confirm_installation

if TYPE_CHECKING:
    from rclone_manager.ui.controller import Controller


class InstallationController:
    def __init__(
        self, owner: Controller, service: InstallationService, cancel: threading.Event
    ) -> None:
        self.owner, self.service, self.cancel = owner, service, cancel
        self._ = owner.frame.translation.gettext
        self.mailbox: queue.Queue[Progress] = queue.Queue(maxsize=1)
        self.progress_lock = threading.Lock()
        self.active = False
        self.stage = Stage.CHECKING
        self.unresolved = False
        self.dependency = Dependency.RCLONE
        self.discovery: Discovery | None = None
        self.missing = {Dependency.RCLONE: False, Dependency.WINFSP: False}
        for dependency in Dependency:
            owner.view.buttons[f"install_{dependency.value}"].Bind(
                wx.EVT_BUTTON,
                lambda event, dependency=dependency: self.review(dependency),
            )
        owner.view.buttons["cancel_install"].Bind(wx.EVT_BUTTON, self.request_cancel)

    def publish(self, progress: Progress) -> None:
        # Worker progress and GUI cancellation can publish concurrently. Hold
        # this short lock across replacement so neither can overfill the slot.
        with self.progress_lock:
            if self.mailbox.full():
                old = self.mailbox.get_nowait()
                if old.stage == Stage.UNKNOWN and old.dependency != progress.dependency:
                    progress = old
            self.mailbox.put_nowait(progress)

    def poll(self) -> None:
        if self.active and not self.owner.busy:
            self.active = False
        with self.progress_lock:
            progress = None if self.mailbox.empty() else self.mailbox.get_nowait()
        if progress is None:
            self.enable()
            return
        self.stage = progress.stage
        self.unresolved = progress.stage == Stage.UNKNOWN
        _ = self._
        texts = {
            Stage.CHECKING: _("Checking installation evidence..."),
            Stage.DOWNLOADING: _("Downloading..."),
            Stage.VERIFYING: _("Verifying hash and installer trust..."),
            Stage.EXTRACTING: _("Validating and extracting the archive..."),
            Stage.INSTALLING: _(
                "Installing. For WinFsp, respond to UAC and use Cancel in the Windows installer if needed."
            ),
            Stage.CANCELLING: _(
                "Cancellation requested; waiting for the download to stop..."
            ),
            Stage.CANCELLED: _(
                "Installation cancelled. Existing installations and preferences were preserved."
            ),
            Stage.RESTART_REQUIRED: _(
                "WinFsp installation requires a Windows restart. Restart when convenient, then check again. Mounting remains unavailable."
            ),
            Stage.READY: _(
                "Installation verified. Select the installed rclone explicitly; mounting has not been tested."
            ),
            Stage.FAILED: _(
                "Installation failed. Review Activity for the safe error and recovery steps."
            ),
            Stage.UNKNOWN: _(
                "Installation outcome is unknown. Staging and journal evidence were retained. Finish the Windows installer, restart Windows if required, then check again. No installation will be repeated automatically."
            ),
        }
        message = texts[progress.stage]
        if progress.completed_bytes is not None:
            locale = self.owner.frame.translation.language
            amount = format_decimal(progress.completed_bytes, locale=locale)
            message += "\n" + (
                _("Downloaded %(bytes)s bytes; total unknown.") % {"bytes": amount}
                if progress.total_bytes is None
                else _("Downloaded %(bytes)s of %(total)s bytes.")
                % {
                    "bytes": amount,
                    "total": format_decimal(progress.total_bytes, locale=locale),
                }
            )
        self.owner.frame.set_installation_status(
            f"{progress.dependency.value}: {message}"
        )
        self.enable()

    def discovered(self, discovery: Discovery) -> None:
        self.discovery = discovery
        self.missing[Dependency.RCLONE] = not any(
            item.state == State.READY
            for item in (
                *discovery.candidates,
                *((discovery.selected,) if discovery.selected else ()),
            )
        )
        self.missing[Dependency.WINFSP] = discovery.winfsp.state == State.MISSING
        self.enable()

    def enable(self) -> None:
        allowed = not self.owner.busy and not self.owner.closing and not self.unresolved
        for dependency in Dependency:
            button = self.owner.view.buttons[f"install_{dependency.value}"]
            button.Enable(allowed and self.missing[dependency])
            button.Show(
                self.missing[dependency]
                or (self.active and self.dependency == dependency)
            )
        self.owner.view.buttons["cancel_install"].Show(self.active)
        self.owner.view.buttons["cancel_install"].Enable(
            self.active
            and not self.cancel.is_set()
            and self.stage
            in {Stage.CHECKING, Stage.DOWNLOADING, Stage.VERIFYING, Stage.EXTRACTING}
        )
        self.owner.view.Layout()

    def review(self, dependency: Dependency) -> None:
        self.owner.submit(
            lambda: self.service.review(dependency),
            self.consented,
            "installation_review",
        )

    def consented(self, offer: Offer) -> None:
        try:
            parent = self.owner.view if self.owner.view.IsShown() else self.owner.frame
            if confirm_installation(parent, offer):
                self.cancel.clear()
                self.active = True
                self.dependency = offer.artifact.dependency
                self.stage = Stage.CHECKING
                self.publish(Progress(self.dependency, Stage.CHECKING))

                def work() -> InstallResult:
                    try:
                        return self.service.install(offer, self.publish)
                    except OperationError as exc:
                        stage = (
                            Stage.UNKNOWN
                            if exc.issue in {Issue.OUTCOME_UNKNOWN, Issue.CLEANUP}
                            else Stage.CANCELLED
                            if exc.issue == Issue.CANCELLED
                            else Stage.FAILED
                        )
                        self.publish(Progress(offer.artifact.dependency, stage))
                        raise

                self.owner.submit(
                    work,
                    self.completed,
                    "installation",
                )
        finally:
            if self.owner.view.IsShown():
                self.owner.view.buttons[
                    f"install_{offer.artifact.dependency.value}"
                ].SetFocus()

    def completed(self, result: InstallResult) -> None:
        self.active = False
        if result.record.dependency == Dependency.RCLONE:
            if self.discovery:
                self.owner.discovered(
                    Discovery(
                        (result.assessment,), self.discovery.winfsp, self.owner.selected
                    )
                )
        else:
            self.owner.refresh()

    def request_cancel(self, event: wx.Event) -> None:
        self.cancel.set()
        self.publish(Progress(self.dependency, Stage.CANCELLING))
        self.enable()
