"""Paged history and notifications for individual runs and queue batches."""

from collections import deque
from typing import TYPE_CHECKING

import wx

from btclone.application.transfer_queue import repeatable
from btclone.domain.models import NotificationMode
from btclone.domain.transfer_queue import QueueResults, QueueSnapshot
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
        # Keep a page of IDs only. Parallel completions can interleave with a re-poll.
        self._notified: deque[str] = deque(maxlen=200)
        self.reported = QueueResults()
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

    def _claim_notification(self, run: TransferRun) -> bool:
        """Mark a result before a modal dialog can start a nested poll."""
        if run.state.active or run.run_id in self._notified:
            return False
        self._notified.append(run.run_id)
        return True

    def notify_queue(self, run: TransferRun, snapshot: QueueSnapshot) -> None:
        """Report one aggregate per batch without announcing paths or stealing focus."""
        if not self._claim_notification(run):
            return
        if run.state == TransferState.FAILED:
            self.controller.owner.frame.SetStatusText(
                self.controller._(
                    "A queued transfer failed. See Transfer history for details."
                )
            )
        self.finish_batch(snapshot, run)

    def finish_batch(
        self, snapshot: QueueSnapshot, run: TransferRun | None = None
    ) -> None:
        """Flush also when the user pauses, holds or removes the remaining jobs."""
        results = snapshot.results
        if snapshot.running or snapshot.next_entry or results == self.reported:
            return
        ui, owner = self.controller, self.controller.owner
        mode = owner.service.settings.notifications
        errors = results.failed - self.reported.failed
        message = ui._(
            "Succeeded: %(done)d · Failed: %(errors)d · Cancelled: %(cancelled)d"
        ) % {
            "done": results.succeeded - self.reported.succeeded,
            "errors": errors,
            "cancelled": results.cancelled - self.reported.cancelled,
        }
        self.reported = results
        owner.frame.SetStatusText(message)
        if mode == NotificationMode.QUIET:
            return
        if (
            run
            and run.state == TransferState.FAILED
            and snapshot.paused
            and not snapshot.restored
        ):
            self.show(run, title=ui._("Transfer failed"))
            return
        if owner.desktop.tray.installed and (errors or mode == NotificationMode.ALL):
            owner.desktop.tray.ShowBalloon(
                ui._("Transfer queue"),
                message,
                flags=wx.ICON_WARNING if errors else wx.ICON_INFORMATION,
            )

    def notify(self, run: TransferRun) -> None:
        """Report each direct run independently, even for the same profile."""
        if not self._claim_notification(run):
            return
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
                if owner.desktop.tray.installed:
                    owner.desktop.tray.ShowBalloon(ui._("Transfer completed"), name)
            return
        self.show(
            run,
            title=ui._("Preview failed") if run.preview else ui._("Transfer failed"),
        )

    def context(self, menu: wx.Menu) -> None:
        ui = self.controller
        run = ui.history_view.selected_run()
        if not run:
            return
        item = menu.Append(wx.ID_ANY, ui._("Run detai&ls..."))
        menu.Bind(wx.EVT_MENU, self.details, id=item.GetId())
        if repeatable(run):
            item = menu.Append(wx.ID_ANY, ui._("Add to &queue again"))
            item.Enable(self.can_repeat(run))
            menu.Bind(wx.EVT_MENU, lambda event: self.repeat(run), id=item.GetId())
        ui.history_view.table.PopupMenu(menu)

    def can_repeat(self, run: TransferRun) -> bool:
        ui = self.controller
        return bool(
            ui.loaded
            and ui.queue.available()
            and not ui.preparing
            and not ui.preview_dialog
            and ui.owner.remotes
            and ui.owner.remotes.ready
            and ui.queue.matches((run.profile,))
        )

    def repeat(self, run: TransferRun) -> None:
        """Repeat the selected run even if a newer result arrived."""
        ui = self.controller
        if not self.can_repeat(run):
            return
        binding = ui.owner.configuration.current.binding
        if binding:
            ui.queue.submit(lambda: ui.service.queue.repeat(run, binding), added=True)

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
            detail_text(
                run,
                ui._,
                ui.view.translation.language,
                ui.view.size_unit,
                saved_profile=ui.view.saved_profile(run),
            ),
            technical_details=transfer_diagnostic_fields(run, ui._),
            rclone_message="\n\n".join(messages),
            _=ui._,
        )
