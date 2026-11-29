"""Paged history and one selectable notification per completed failed run."""

from time import monotonic
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import NotificationMode
from btclone.domain.transfers import TransferRun, TransferState
from btclone.ui.dialogs import show_details
from btclone.ui.transfer_text import (
    detail_text,
    profile_text,
    run_name,
    transfer_diagnostic_fields,
)

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class TransferHistory:
    def __init__(self, controller: TransferController) -> None:
        self.controller = controller
        self.before = ""
        self.notified = ""
        self.balloon_after = 0.0
        view = controller.history_view
        view.older.Bind(wx.EVT_BUTTON, self.older)
        view.newest.Bind(wx.EVT_BUTTON, self.newest)

    def enable(self) -> None:
        ui = self.controller
        available = ui.loaded and not ui.owner.busy and not ui.owner.closing
        ui.history_view.older.Enable(available and len(ui.history_view.runs) == 200)
        ui.history_view.newest.Enable(available and bool(self.before))

    def older(self, event=None) -> None:
        if self.controller.owner.busy or self.controller.owner.closing:
            return
        if self.controller.history_view.runs:
            self.before = self.controller.history_view.runs[-1].run_id
            self.controller.reload()

    def newest(self, event=None) -> None:
        if self.controller.owner.busy or self.controller.owner.closing:
            return
        self.before = ""
        self.controller.reload()

    def notify(self, run: TransferRun) -> None:
        """Mark before entering a nested modal loop so polling cannot repeat it."""
        if run.state.active or self.notified == run.run_id:
            return
        self.notified = run.run_id
        ui, owner = self.controller, self.controller.owner
        mode = owner.service.settings.notifications
        if mode == NotificationMode.QUIET:
            return
        if run.state != TransferState.FAILED:
            if (
                mode == NotificationMode.ALL
                and not run.preview
                and run.state == TransferState.SUCCEEDED
            ):
                name = run_name(run, ui._)
                owner.frame.SetStatusText(
                    ui._("Transfer completed: %(name)s") % {"name": name}
                )
                now = monotonic()
                if owner.desktop.tray.installed and now >= self.balloon_after:
                    self.balloon_after = now + 30
                    owner.desktop.tray.ShowBalloon(ui._("Transfer completed"), name)
            return
        self.show(
            run,
            title=ui._("Preview failed") if run.preview else ui._("Transfer failed"),
        )

    def details(self, event=None) -> None:
        ui = self.controller
        if run := ui.history_view.selected_run():
            self.show(run)

    def profile_details(self) -> None:
        ui = self.controller
        selected = ui.view.selected()
        if selected is None:
            return
        run = next(
            (
                r
                for r in ui.view.latest_runs
                if r.profile.profile_id == selected.profile_id
            ),
            None,
        )
        if run:
            self.show(run)
        else:
            show_details(
                ui.owner.frame,
                ui._("Transfer details"),
                profile_text(selected, ui._, ui.view.translation.language)
                + "\n\n"
                + ui._("No recorded run"),
            )

    def show(self, run: TransferRun, *, title: str = "") -> None:
        ui = self.controller
        messages, incomplete = ui.service.error_output(run.run_id)
        if incomplete:
            messages += (ui._("Some diagnostic details are unavailable."),)
        show_details(
            ui.owner.frame,
            title or ui._("Transfer details"),
            detail_text(run, ui._, ui.view.translation.language, ui.view.size_unit),
            technical_details=transfer_diagnostic_fields(run, ui._),
            rclone_message="\n\n".join(messages),
            _=ui._,
        )
