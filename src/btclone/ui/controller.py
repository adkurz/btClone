"""Serialized work, bounded result queue and GUI-thread-only delivery."""

import queue
import threading
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from logging import Logger
from typing import TypeVar

import wx

from btclone.application.configurations import ConfigBindingService
from btclone.application.mounts import MountService
from btclone.application.remotes import RemoteService
from btclone.application.scheduling import Scheduler
from btclone.application.services import PreferencesService
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import (
    Assessment,
    Discovery,
    Issue,
    OperationError,
    State,
)
from btclone.domain.remotes import RemoteDraftCleanupError
from btclone.infrastructure.activity import CODES, Activity
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.config_controller import ConfigurationController
from btclone.ui.dependency_text import (
    rclone_details,
    rclone_summary,
    winfsp_details,
    winfsp_summary,
)
from btclone.ui.desktop import DesktopIntegration
from btclone.ui.dialogs import show_details, show_error
from btclone.ui.frame import MainFrame
from btclone.ui.messages import activity_text, issue_text, state_text
from btclone.ui.mount_controller import MountController
from btclone.ui.operation_result import result_issue
from btclone.ui.remote_controller import RemoteController
from btclone.ui.transfer_controller import TransferController

T = TypeVar("T")
MAX_PENDING_ACTIONS = 8


class Controller:
    def __init__(
        self,
        frame: MainFrame,
        service: PreferencesService,
        logger: Logger,
        cancel: threading.Event,
        events: tuple[Activity, ...],
        configurations: ConfigBindingService | None = None,
        mounts: MountService | None = None,
        login: bool = False,
        transfers: TransferService | None = None,
        scheduler: Scheduler | None = None,
    ) -> None:
        self.frame = frame
        self.view = frame.installation_window
        self.started = False
        self.startup_discovery = False
        self.discovering = False
        self.winfsp_details = ""
        self.winfsp_ready = False
        self.winfsp_state = State.NOT_CHECKED
        self.service = service
        frame.transfers.size_unit = service.settings.size_unit
        self.logger = logger
        self.operation_activity = OperationActivity(logger)
        self.activity_issue = Issue.NONE
        self.cancel = cancel
        self._ = frame.translation.gettext
        self.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="application"
        )
        self.results: queue.Queue[Callable[[], None]] = queue.Queue(maxsize=4)
        self.busy = False
        self.background = False
        self.after_background: deque[tuple[int, Callable[[], None]]] = deque()
        self._delivering = 0
        self._poll_transfers_first = False
        self.closing = False
        self.candidates: tuple[Assessment, ...] = ()
        self.selected = service.settings.selected
        self.events: deque[Activity] = deque(events, maxlen=200)
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, self._drain, self.timer)
        frame.Bind(wx.EVT_CLOSE, self._close)
        self.timer.Start(50)
        for key in ("browse", "refresh"):
            handler = self.browse if key == "browse" else self.refresh
            self.view.buttons[key].Bind(wx.EVT_BUTTON, handler)
        frame.Bind(wx.EVT_MENU, self.refresh, id=frame.actions["refresh"])
        frame.Bind(
            wx.EVT_MENU, self.open_installations, id=frame.actions["installations"]
        )
        self.view.buttons["select"].Bind(wx.EVT_BUTTON, self.select)
        self.view.buttons["select"].Disable()
        self.view.buttons["details"].Bind(wx.EVT_BUTTON, self._review)
        self.view.rclone_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self._row)
        self.view.rclone_list.Bind(wx.EVT_LIST_ITEM_DESELECTED, self._row)
        self.view.rclone_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._review)
        self.view.rclone_list.Bind(wx.EVT_CONTEXT_MENU, self._context)
        self.view.Bind(wx.EVT_CHAR_HOOK, self._selector_key)
        frame.summary_details.Bind(wx.EVT_BUTTON, self.details)
        frame.Bind(
            wx.EVT_MENU,
            lambda event: self._page(frame.activity),
            id=frame.actions["activity"],
        )
        frame.Bind(
            wx.EVT_MENU,
            lambda event: self.desktop.open_preferences(),
            id=frame.actions["preferences"],
        )
        frame.Bind(
            wx.EVT_MENU, lambda event: self.desktop.exit(), id=frame.actions["exit"]
        )
        frame.Bind(wx.EVT_MENU, self.help, id=frame.actions["help"])
        frame.Bind(
            wx.EVT_MENU,
            lambda event: wx.LaunchDefaultBrowser("https://rclone.org/install/"),
            id=frame.actions["rclone_help"],
        )
        frame.Bind(
            wx.EVT_MENU,
            lambda event: wx.LaunchDefaultBrowser("https://winfsp.dev/rel/"),
            id=frame.actions["winfsp_help"],
        )
        self.render_activity()
        self.configuration = (
            ConfigurationController(self, configurations) if configurations else None
        )
        if not self.configuration:
            frame.GetMenuBar().Enable(frame.actions["configuration"], False)
        self.remotes = (
            RemoteController(self, RemoteService(configurations))
            if configurations
            else None
        )
        if not self.remotes:
            frame.remotes.show_load_error()
            for key in frame.remote_captions:
                frame.GetMenuBar().Enable(frame.actions[key], False)
        self.mounts = MountController(self, mounts) if mounts else None
        if not self.mounts:
            for key in frame.mount_captions:
                frame.GetMenuBar().Enable(frame.actions["mount_" + key], False)
        self.desktop = DesktopIntegration(self, login)
        self.transfers = (
            TransferController(self, transfers, scheduler) if transfers else None
        )
        if not self.transfers:
            for key in frame.transfer_captions:
                frame.GetMenuBar().Enable(frame.actions["transfer_" + key], False)
            frame.GetMenuBar().Enable(frame.actions["transfer_run_details"], False)
        if self.configuration:
            self.configuration.enable()

    def start(self) -> None:
        """Revalidate the saved choice; show selection only when it needs attention."""
        if self.started:
            return
        self.started = True
        self.startup_discovery = True
        if self.selected is None and not self.desktop.login:
            self.open_installations()
        self._discover()

    def open_installations(
        self, event: wx.Event | None = None, *, fallback: wx.Window | None = None
    ) -> None:
        self.view.open(fallback=fallback)

    def _selector_key(self, event: wx.KeyEvent) -> None:
        # The modeless dialog has no menu bar of its own. Preserve the usual
        # recheck shortcuts while its list/buttons have keyboard focus.
        if event.GetKeyCode() == wx.WXK_F5 or (
            event.ControlDown() and event.GetKeyCode() == ord("R")
        ):
            self.refresh()
        elif event.GetKeyCode() == wx.WXK_F1:
            self.help(event)
        elif event.ControlDown() and event.GetKeyCode() in (ord("L"), ord(",")):
            self.view.Close()
            if event.GetKeyCode() == ord("L"):
                self._page(self.frame.activity)
            else:
                self.desktop.open_preferences()
        else:
            event.Skip()

    def _page(self, page: wx.Window) -> None:
        self.frame.notebook.SetSelection(self.frame.notebook.FindPage(page))
        self.frame.activity_text.SetFocus()
        if page == self.frame.activity:
            self.desktop.reload_activity()

    def submit(
        self,
        work: Callable[[], T],
        complete: Callable[[T], None],
        code: str,
        *,
        background: bool = False,
        failed: Callable[[Issue], None] | None = None,
    ) -> None:
        """Queue work; deliver failure cleanup on the GUI thread before its error."""
        if code not in CODES:
            raise ValueError("Unknown activity code")
        if self.busy and self.background and not background and not self.closing:
            if len(self.after_background) >= MAX_PENDING_ACTIONS:
                self._queue_full(failed)
                return
            self.after_background.append(
                (
                    self._delivering,
                    lambda: self.submit(work, complete, code, failed=failed),
                )
            )
            return
        if self.busy or self.closing:
            return
        self.busy = True
        self.background = background
        if not background:
            try:
                self.frame.SetStatusText(self._("Working..."))
                self._enable(False)
            except Exception:
                self.results.put(
                    lambda: self._operation_failed(
                        Issue.UNEXPECTED, code, background, failed
                    )
                )
                return

        def run() -> None:
            try:
                value = work()

                def deliver() -> None:
                    complete(value)
            except Exception as exc:
                # Never log exception strings: a child program can emit secrets.
                issue = (
                    exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
                )

                cleanup_failed = isinstance(exc, RemoteDraftCleanupError)

                def deliver(issue: Issue = issue) -> None:
                    self._operation_failed(
                        issue, code, background, failed, cleanup_failed=cleanup_failed
                    )

                code_to_record = "error"
            else:
                code_to_record = "" if background else code
                try:
                    issue = result_issue(value)
                except Exception:
                    # Classification is presentation metadata, not a failed save.
                    issue = Issue.UNEXPECTED

            # Logging has its own outcome. A full disk after a committed save
            # must neither select the failure callback nor roll back live state.
            activity_event, configuration_view, delivery_issue = (
                self._operation_readback(code_to_record, issue)
            )
            operation_delivery = deliver

            def deliver_with_configuration() -> None:
                self._deliver_operation(
                    operation_delivery,
                    configuration_view,
                    activity_event,
                    delivery_issue,
                    failed if code_to_record != "error" else None,
                )

            self.results.put(deliver_with_configuration)
            self.operation_activity.flush_async()

        try:
            self.executor.submit(run)
        except Exception:
            self.results.put(
                lambda: self._operation_failed(
                    Issue.UNEXPECTED, code, background, failed
                )
            )

    def _operation_readback(
        self, code: str, issue: Issue
    ) -> tuple[Activity | None, ConfigView | None, Issue]:
        """Prepare nonsecret delivery metadata without losing the operation result."""
        delivery_issue = Issue.NONE
        try:
            event = self.operation_activity.append(code, issue) if code else None
        except Exception:
            event = None
            delivery_issue = Issue.ACTIVITY_STORAGE
        try:
            view = self._take_configuration_view()
        except Exception:
            # Revoke stale UI readiness before completion can request more work.
            view = ConfigView(None, ConfigState.UNAVAILABLE)
            delivery_issue = Issue.UNEXPECTED
        return event, view, delivery_issue

    def _deliver_operation(
        self,
        deliver: Callable[[], None],
        view: ConfigView | None,
        event: Activity | None,
        issue: Issue,
        failed: Callable[[Issue], None] | None,
    ) -> None:
        """GUI-only: a readback/render failure cannot swallow the saved result."""
        if view is not None and self.configuration:
            try:
                self.configuration.render(view)
            except Exception:
                self.configuration.current = ConfigView(None, ConfigState.UNAVAILABLE)
                if self.remotes:
                    self.remotes.ready = self.remotes.writable = False
                issue = Issue.UNEXPECTED
        if event:
            self.events.append(event)
        try:
            deliver()
        except Exception:
            # A failed success presentation must still release its modal draft.
            # Do not retry a failure callback that already ran and raised.
            try:
                if failed is not None:
                    failed(Issue.UNEXPECTED)
            except Exception:
                # Cleanup failure is reported through the same safe issue below.
                issue = Issue.UNEXPECTED
            issue = Issue.UNEXPECTED
        self.activity_status(self.operation_activity.issue)
        if issue != Issue.NONE and not self.closing:
            self.error(issue)

    def _take_configuration_view(self) -> ConfigView | None:
        """Worker-only readback; the latest transfer view takes precedence."""
        configuration_view = (
            self.mounts.service.take_configuration_view() if self.mounts else None
        )
        if self.transfers:
            transfer_view = self.transfers.service.take_configuration_view()
            if transfer_view is not None:
                configuration_view = transfer_view
        return configuration_view

    def _queue_full(self, failed: Callable[[Issue], None] | None) -> None:
        """Reject only the new action while holding modal FIFO delivery ownership."""
        # A rejected modal save needs its own failure cleanup. Hold
        # accepted actions while the selectable error runs a modal loop.
        self._delivering += 1
        try:
            if failed is not None:
                failed(Issue.WORK_QUEUE_FULL)
            self.error(Issue.WORK_QUEUE_FULL)
        finally:
            self._delivering -= 1

    def _operation_failed(
        self,
        issue: Issue,
        code: str,
        background: bool,
        failed: Callable[[Issue], None] | None,
        *,
        cleanup_failed: bool = False,
    ) -> None:
        """GUI-only: clean up the operation before showing its safe failure."""
        try:
            if failed is not None:
                failed(issue)
        finally:
            if cleanup_failed:
                self.error(issue, cleanup_failed=True)
            else:
                self._show_operation_failure(issue, code, background)

    def _show_operation_failure(
        self, issue: Issue, code: str, background: bool
    ) -> None:
        """Report the safe original error even if a modal cleanup hook raises."""
        if background and code == "transfer":
            # The transfer controller owns once-per-failure dialogs;
            # it also preserves status/history during polling retries.
            pass
        elif background and self.mounts:
            self.mounts.loaded = True
            self.frame.mounts.status.set_text(issue_text(issue, self._))
        else:
            self.error(issue)

    def _continue_foreground(self) -> None:
        """Keep accepted FIFO work ahead of polls, after completion/modal owners.

        A nested modal completion can queue its own Save behind a status poll.
        Allow that continuation to finish its owner; older outer actions wait
        until the modal callback returns. Entries at the same depth stay FIFO.
        """
        if self.after_background and not self.busy and not self.closing:
            for index, (depth, action) in enumerate(self.after_background):
                if depth >= self._delivering:
                    del self.after_background[index]
                    action()
                    break

    def _poll(self) -> None:
        """Offer idle time only after already queued results have been delivered."""
        self._continue_foreground()
        if self.closing:
            return
        self.operation_activity.flush_async()
        self.activity_status(self.operation_activity.issue)
        if self.closing:
            return
        session_ending = self.desktop.poll()
        if not self.closing and not self.busy:
            # Rotate only after a supervisor actually takes the worker. A slow
            # batch can already be due again on completion; fixed priority would
            # then starve the other supervisor, including transfer cancellation.
            mounts = None if session_ending else self.mounts
            pollers = (mounts, self.transfers)
            if self._poll_transfers_first:
                pollers = (self.transfers, mounts)
            for supervisor in pollers:
                if supervisor is not None:
                    supervisor.poll()
                    if self.busy:
                        self._poll_transfers_first = supervisor is self.mounts
                        break

    def _drain(self, event: wx.TimerEvent) -> None:
        try:
            callback = self.results.get_nowait()
        except queue.Empty:
            self._poll()
            return
        self.busy = False
        if self.closing:
            self._dispose()
            return
        self._delivering += 1
        try:
            enable_issue = Issue.NONE
            if not self.background:
                try:
                    self._enable(True)
                    self.frame.SetStatusText(self._("Ready"))
                except Exception:
                    enable_issue = Issue.UNEXPECTED
            callback()
            if enable_issue != Issue.NONE and not self.closing:
                self.error(enable_issue)
            self.render_activity()
        finally:
            self._delivering -= 1
            self._continue_foreground()
            if not self.busy and not self.closing:
                # Selection during a background batch can disable another
                # panel's actions. Refresh after delivery and queued follow-ups,
                # without changing focus or enabling work while still busy.
                try:
                    self._enable(True)
                except Exception:
                    self.error(Issue.UNEXPECTED)

    def activity_status(self, issue: Issue) -> None:
        """Keep a separate, nonmodal warning without changing operation outcomes."""
        previous, self.activity_issue = self.activity_issue, issue
        if self.closing:
            return  # A successful completion can itself finish safe Exit.
        if issue != previous:
            if issue != Issue.NONE:
                self.frame.SetStatusText(issue_text(issue, self._))
            elif self.frame.GetStatusBar().GetStatusText() == issue_text(
                previous, self._
            ):
                self.frame.SetStatusText(self._("Ready"))
            self.render_activity()

    def _enable(self, enabled: bool) -> None:
        for key in ("browse", "refresh"):
            self.view.buttons[key].Enable(enabled)
        self.frame.GetMenuBar().Enable(self.frame.actions["refresh"], enabled)
        self.frame.preferences_window.available = enabled
        self.frame.preferences_window.update_buttons()
        self._row(None)
        if self.configuration:
            self.configuration.enable()
        if self.remotes:
            self.remotes.enable()
        if self.mounts:
            self.mounts.enable()
        if self.transfers:
            self.transfers.enable()

    def refresh(self, event: wx.Event | None = None) -> None:
        # The modeless selector owns rechecks regardless of the underlying tab.
        if self.view.IsShown():
            self._discover(rescan=True)
            return
        if self.transfers and self.frame.notebook.GetCurrentPage() in (
            self.frame.transfers,
            self.frame.transfer_history,
        ):
            self.transfers.recovery.refresh()
            return
        if self.mounts and self.frame.notebook.GetCurrentPage() == self.frame.mounts:
            self.mounts.reload()
            return
        # The visible installation selector owns user-requested rechecks.
        if (
            not self.view.IsShown()
            and self.frame.notebook.GetCurrentPage() == self.frame.remotes
            and self.remotes
        ):
            self.remotes.refresh()
            return
        self._discover()

    def _discover(self, *, rescan: bool = False) -> None:
        """Check dependencies even when startup leaves the selector hidden."""
        if self.discovering or self.closing or (self.busy and not self.background):
            return
        self.discovering = True
        self.view.search_status.set_text(
            self._("Searching for rclone installations...")
        )
        focus = wx.Window.FindFocus() if rescan else None

        def restore_focus() -> None:
            current = wx.Window.FindFocus()
            if (
                focus
                and self.view.IsShown()
                and self.view.IsDescendant(focus)
                and not focus.IsBeingDeleted()
                and current
                and self.view.IsDescendant(current)
            ):
                focus.SetFocus()

        def complete(discovery: Discovery) -> None:
            self.discovering = False
            self.discovered(discovery)
            restore_focus()

        def failed(issue: Issue) -> None:
            self.discovering = False
            if self.startup_discovery and self.remotes:
                self.frame.remotes.show_load_error()
            self.view.search_status.set_text(
                self._("Could not check for rclone installations.")
            )
            restore_focus()

        self.submit(
            lambda: self.service.discover(rescan=rescan),
            complete,
            "discovery",
            failed=failed,
        )

    def discovered(self, discovery: Discovery) -> None:
        marked = self._candidate()
        self.candidates = discovery.candidates
        self.selected = discovery.selected
        self._render_candidates(marked.path if marked is not None else "")
        self.view.search_status.set_text(
            ""
            if self.candidates
            else self._(
                "No rclone installations found. Choose an existing rclone.exe, "
                "or install rclone outside btClone and search again."
            )
        )
        self.winfsp_state = discovery.winfsp.state
        self.render_selected()
        self.winfsp_details = winfsp_details(discovery.winfsp, self._)
        self.winfsp_ready = discovery.winfsp.state == State.READY
        message = winfsp_summary(discovery.winfsp, self._)
        self.view.winfsp.set_text(
            self._("WinFsp is missing. Mounting is unavailable.")
            if self.winfsp_state == State.MISSING
            else message
        )
        self.frame.set_overview_status("winfsp", message)
        if self.mounts:
            if not self.winfsp_ready:
                self.frame.mounts.status.set_text(
                    issue_text(Issue.MOUNT_DEPENDENCY, self._)
                )
            self.mounts.enable()

        if self.startup_discovery:
            self.startup_discovery = False
            if (
                self.selected is not None
                and self.selected.state != State.READY
                and not self.desktop.login
            ):
                self.open_installations()
            if self.selected is None or self.selected.state != State.READY:
                self.desktop.login_pending = False

        if self.configuration:
            self.configuration.dependency_changed()

    def _render_candidates(self, marked_path: str) -> None:
        table = self.view.rclone_list
        saved_path = self.selected.path.casefold() if self.selected else ""
        marked_path = marked_path.casefold()
        table.DeleteAllItems()
        for index, candidate in enumerate(self.candidates):
            path = candidate.path.casefold()
            version = candidate.version or self._("Unknown")
            if path == saved_path:
                version = self._("%(version)s (saved)") % {"version": version}
            table.InsertItem(index, version)
            table.SetItem(index, 1, state_text(candidate.state, self._))
            table.SetItem(index, 2, candidate.path)
            table.SetItemData(index, index)
            if path == marked_path:
                table.Select(index)
                table.Focus(index)
                table.EnsureVisible(index)
        self._row(None)

    def render_selected(self) -> None:
        message = rclone_summary(self.selected, self._)
        self.frame.set_overview_status("rclone", message)
        self.view.selected_status.set_text(
            self._("Saved selection: %(summary)s") % {"summary": message}
            if self.selected is not None
            else message
        )
        needs_setup = (
            self.selected is None
            or self.selected.state == State.MISSING
            or self.winfsp_state == State.MISSING
        )
        self.frame.set_overview_status(
            "guidance",
            self._(
                "Detect dependencies and select an existing rclone through Tools > Installations."
            )
            if needs_setup
            else "",
        )

    def details(self, event: wx.Event | None = None) -> None:
        show_details(
            self.frame,
            self._("Installation details"),
            "\n\n".join(
                filter(
                    None,
                    (
                        rclone_details(self.selected, self._),
                        self.winfsp_details,
                    ),
                )
            ),
        )

    def _candidate(self) -> Assessment | None:
        row = self.view.rclone_list.GetFirstSelected()
        if row < 0:
            return None
        identity = self.view.rclone_list.GetItemData(row)
        return self.candidates[identity] if identity < len(self.candidates) else None

    def _can_use(self, candidate: Assessment | None) -> bool:
        return (
            not self.busy
            and not self.closing
            and candidate is not None
            and candidate.state == State.READY
            and (
                self.selected is None
                or self.selected.path.casefold() != candidate.path.casefold()
            )
        )

    def _row(self, event: wx.Event | None) -> None:
        candidate = self._candidate()
        self.view.buttons["select"].Enable(self._can_use(candidate))
        self.view.buttons["details"].Enable(candidate is not None)

    def _review(self, event: wx.Event | None) -> None:
        candidate = self._candidate()
        if candidate is not None:
            show_details(
                self.view, self._("Rclone details"), rclone_details(candidate, self._)
            )

    def _context(self, event: wx.ContextMenuEvent) -> None:
        position = event.GetPosition()
        table = self.view.rclone_list
        if position != wx.DefaultPosition:
            row, _flags = table.HitTest(table.ScreenToClient(position))
            selected_row = table.GetFirstSelected()
            if selected_row >= 0:
                table.Select(selected_row, False)
            if row >= 0:
                table.Select(row)
                table.Focus(row)
        else:
            row = table.GetFocusedItem()
            if row >= 0:
                selected_row = table.GetFirstSelected()
                if selected_row >= 0:
                    table.Select(selected_row, False)
                table.Select(row)
        menu = wx.Menu()
        try:
            item = menu.Append(wx.ID_ANY, self._("Review details"))
            use = menu.Append(wx.ID_ANY, self._("Use selection"))
            candidate = self._candidate()
            menu.Enable(item.GetId(), candidate is not None)
            menu.Enable(use.GetId(), self._can_use(candidate))
            menu.Bind(wx.EVT_MENU, self._review, id=item.GetId())
            menu.Bind(wx.EVT_MENU, self.select, id=use.GetId())
            table.PopupMenu(menu)
        finally:
            menu.Destroy()
            table.SetFocus()

    def browse(self, event: wx.Event) -> None:
        dialog = wx.FileDialog(
            self.view,
            self._("Choose an existing rclone executable"),
            wildcard=self._("Windows executables (*.exe)|*.exe"),
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        try:
            if dialog.ShowModal() == wx.ID_OK:
                path = dialog.GetPath()
                self.submit(
                    lambda: self.service.select(path), self.selected_result, "selection"
                )
        finally:
            dialog.Destroy()
            if self.view.IsShown():
                self.view.rclone_list.SetFocus()

    def select(self, event: wx.Event) -> None:
        candidate = self._candidate()
        if candidate is not None and self._can_use(candidate):
            self.submit(
                lambda: self.service.select(candidate.path),
                self.selected_result,
                "selection",
            )

    def selected_result(self, assessment: Assessment) -> None:
        self.selected = assessment
        path = assessment.path.casefold()
        for index, candidate in enumerate(self.candidates):
            if candidate.path.casefold() == path:
                self.candidates = (
                    self.candidates[:index]
                    + (assessment,)
                    + self.candidates[index + 1 :]
                )
                break
        else:
            self.candidates = (assessment, *self.candidates)
        self._render_candidates(assessment.path)
        if not self.discovering:
            self.view.search_status.set_text("")
        self.render_selected()
        if self.configuration:
            self.configuration.dependency_changed()

    def render_activity(self) -> None:
        text = "\n\n".join(
            f"{self.frame.translation.time(item.timestamp)}  {activity_text(item.code, self._)}"
            + (
                "\n" + issue_text(item.issue, self._)
                if item.issue != Issue.NONE
                else ""
            )
            for item in self.events
        )
        if self.activity_issue != Issue.NONE:
            text += "\n\n" + issue_text(self.activity_issue, self._)
        if self.frame.activity_text.GetValue() != text:
            self.frame.activity_text.ChangeValue(text)

    def error(self, issue: Issue, *, cleanup_failed: bool = False) -> None:
        self.desktop.login_pending = False
        if self.mounts:
            self.mounts.starting = False
        if self.remotes and issue in {
            Issue.REMOTE_STALE,
            Issue.CONFIG_CONFLICT,
            Issue.CONFIG_RECOVERY,
        }:
            self.remotes.ready = False
            self.remotes.enable()
        if self.configuration and issue.value.startswith(
            ("config_", "credential", "rc")
        ):
            self.configuration.render(
                replace(
                    self.configuration.current,
                    state=ConfigState.UNAVAILABLE,
                    remote_rows=None,
                )
            )
        message = issue_text(issue, self._)
        if cleanup_failed and issue != Issue.CLEANUP:
            message += "\n\n" + issue_text(Issue.CLEANUP, self._)
        if not self.frame.IsShown() or self.frame.IsIconized():
            self.frame.SetStatusText(message)
            return
        focus = wx.Window.FindFocus()
        show_error(
            self.frame.preferences_window
            if self.frame.preferences_window.IsModal()
            else self.view
            if self.view.IsShown()
            else self.frame,
            self._("Error"),
            message,
            self._("Safe diagnostic code: %(code)s") % {"code": issue.value},
            self._("Details"),
        )
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()

    def help(self, event: wx.Event) -> None:
        if self.transfers and self.frame.notebook.GetCurrentPage() in (
            self.frame.transfers,
            self.frame.transfer_history,
        ):
            self.transfers.help()
            return
        if self.mounts and self.frame.notebook.GetCurrentPage() == self.frame.mounts:
            self.mounts.help()
            return
        if self.remotes and self.frame.notebook.GetCurrentPage() == self.frame.remotes:
            self.remotes.help()
            return
        show_error(
            self.view if self.view.IsShown() else self.frame,
            self._("Help"),
            self._(
                "Open Tools > Installations to review the saved rclone selection. Use a detected installation, choose an existing rclone.exe, or search again. WinFsp is checked separately and is required only for mounting. Install dependencies outside btClone. Installation details are available from the overview. Use Preferences to save the interface language. Activity keeps recent results and errors."
            ),
            self._(
                "F5 / Ctrl+R: check again\nCtrl+L: Activity\nCtrl+,: Preferences\nShift+F10 / Menu key: row actions\nEnter: review details\nAlt+F4: close"
            ),
            self._("Keyboard shortcuts"),
        )

    def _close(self, event: wx.CloseEvent) -> None:
        explicit = self.desktop.exit_requested
        self.desktop.exit_requested = False
        if (
            event.CanVeto()
            and not explicit
            and self.service.settings.close_to_tray
            and self.desktop.hide()
        ):
            event.Veto()
            return
        if self.transfers and not self.transfers.request_exit():
            if event.CanVeto():
                event.Veto()
            return
        if self.mounts and not self.mounts.request_exit():
            if event.CanVeto():
                event.Veto()
            return
        self.closing = True
        self.cancel.set()
        if self.busy and event.CanVeto():
            event.Veto()
            self.frame.SetStatusText(
                self._("Closing; waiting for the current check to stop...")
            )
            return
        self._dispose()

    def _dispose(self) -> None:
        self.after_background.clear()
        self.timer.Stop()
        if self.desktop.shutdown:
            self.desktop.shutdown.close()
        self.desktop.tray.dispose()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.operation_activity.close()
        self.frame.Destroy()
