"""Serialized work, bounded result queue and GUI-thread-only delivery."""

import queue
import threading
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from logging import Logger
from typing import TypeVar

import wx

from rclone_manager.application.installations import InstallationService
from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.models import (
    Assessment,
    Discovery,
    Issue,
    Language,
    OperationError,
    State,
)
from rclone_manager.infrastructure.activity import Activity, record
from rclone_manager.ui.dialogs import show_error
from rclone_manager.ui.frame import MainFrame
from rclone_manager.ui.installation_controller import InstallationController
from rclone_manager.ui.messages import activity_text, issue_text, state_text

T = TypeVar("T")


class Controller:
    def __init__(
        self,
        frame: MainFrame,
        service: PreferencesService,
        logger: Logger,
        cancel: threading.Event,
        events: tuple[Activity, ...],
        installations: InstallationService | None = None,
        install_cancel: threading.Event | None = None,
    ) -> None:
        self.frame = frame
        self.service = service
        self.logger = logger
        self.cancel = cancel
        self._ = frame.translation.gettext
        self.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="application"
        )
        self.results: queue.Queue[Callable[[], None]] = queue.Queue(maxsize=4)
        self.busy = False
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
            frame.buttons[key].Bind(wx.EVT_BUTTON, handler)
            frame.Bind(wx.EVT_MENU, handler, id=frame.actions[key])
        frame.buttons["select"].Bind(wx.EVT_BUTTON, self.select)
        frame.buttons["select"].Disable()
        frame.rclone_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self._row)
        frame.rclone_list.Bind(wx.EVT_LIST_ITEM_DESELECTED, self._row)
        frame.rclone_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._review)
        frame.rclone_list.Bind(wx.EVT_CONTEXT_MENU, self._context)
        frame.Bind(
            wx.EVT_MENU, lambda event: self._page(1), id=frame.actions["activity"]
        )
        frame.Bind(
            wx.EVT_MENU, lambda event: self._page(2), id=frame.actions["preferences"]
        )
        frame.Bind(wx.EVT_MENU, lambda event: frame.Close(), id=frame.actions["exit"])
        frame.Bind(wx.EVT_MENU, self.help, id=frame.actions["help"])
        frame.buttons["rclone_help"].Bind(
            wx.EVT_BUTTON,
            lambda event: wx.LaunchDefaultBrowser("https://rclone.org/install/"),
        )
        frame.buttons["winfsp_help"].Bind(
            wx.EVT_BUTTON,
            lambda event: wx.LaunchDefaultBrowser("https://winfsp.dev/rel/"),
        )
        frame.save.Bind(wx.EVT_BUTTON, self.save)
        self.render_activity()
        self.installations = (
            InstallationController(
                self, installations, install_cancel or threading.Event()
            )
            if installations
            else None
        )

    def _page(self, index: int) -> None:
        self.frame.notebook.SetSelection(index)
        (self.frame.activity_text if index == 1 else self.frame.language).SetFocus()

    def submit(
        self, work: Callable[[], T], complete: Callable[[T], None], code: str
    ) -> None:
        if self.busy or self.closing:
            return
        self.busy = True
        self.frame.SetStatusText(self._("Working..."))
        self._enable(False)

        def run() -> None:
            try:
                value = work()
                issue = Issue.NONE
                if isinstance(value, Discovery):
                    assessments = (*value.candidates, value.winfsp)
                    issue = next(
                        (
                            item.issue
                            for item in assessments
                            if item.issue != Issue.NONE
                        ),
                        Issue.NONE,
                    )
                event = record(self.logger, code, issue)

                def deliver() -> None:
                    self.events.append(event)
                    complete(value)
            except Exception as exc:
                # Never log exception strings: a child program can emit secrets.
                issue = (
                    exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
                )
                try:
                    event = record(self.logger, "error", issue)
                except OSError:
                    event = None

                def deliver(
                    issue: Issue = issue, event: Activity | None = event
                ) -> None:
                    if event:
                        self.events.append(event)
                    self.error(issue)

            self.results.put(deliver)

        self.executor.submit(run)

    def _drain(self, event: wx.TimerEvent) -> None:
        if self.installations and not self.closing:
            self.installations.poll()
        try:
            callback = self.results.get_nowait()
        except queue.Empty:
            return
        self.busy = False
        if self.closing:
            self._dispose()
            return
        self._enable(True)
        self.frame.SetStatusText(self._("Ready"))
        callback()
        self.render_activity()

    def _enable(self, enabled: bool) -> None:
        for key in ("browse", "refresh"):
            self.frame.buttons[key].Enable(enabled)
            self.frame.GetMenuBar().Enable(self.frame.actions[key], enabled)
        self.frame.save.Enable(enabled)
        self._row(None)
        if self.installations:
            self.installations.enable()

    def refresh(self, event: wx.Event | None = None) -> None:
        def work() -> Discovery:
            if self.installations:
                self.installations.service.check(self.installations.publish)
            return self.service.discover()

        self.submit(work, self.discovered, "discovery")

    def discovered(self, discovery: Discovery) -> None:
        self.candidates = discovery.candidates
        self.selected = discovery.selected
        if self.installations:
            self.installations.discovered(discovery)
        table = self.frame.rclone_list
        table.DeleteAllItems()
        for index, candidate in enumerate(self.candidates):
            table.InsertItem(index, candidate.path)
            table.SetItem(index, 1, candidate.version)
            table.SetItem(index, 2, state_text(candidate.state, self._))
            table.SetItemData(index, index)
        if self.candidates:
            table.Select(0)
            table.Focus(0)
        self.frame.details.SetValue(self.describe(self.selected))
        winfsp = discovery.winfsp
        self.frame.winfsp.SetValue(
            self._("%(state)s; version: %(version)s; path: %(path)s")
            % {
                "state": self._("Installed (mounting not tested)")
                if winfsp.state == State.READY
                else state_text(winfsp.state, self._),
                "version": winfsp.version or self._("Unknown"),
                "path": winfsp.path,
            }
            + (
                "\n" + issue_text(winfsp.issue, self._)
                if winfsp.issue != Issue.NONE
                else ""
            )
        )

    def describe(self, assessment: Assessment | None) -> str:
        if assessment is None:
            return self._(
                "No rclone has been selected. Choose a verified candidate or browse for an executable. Configuration management remains unavailable until rclone is selected."
            )
        return self._(
            "Path: %(path)s\nVersion: %(version)s\nState: %(state)s\nArchitecture: %(architecture)s\nChecked: %(checked)s\nSHA-256 (change detection only): %(hash)s\nOwnership: %(ownership)s\nOnly dependency discovery has been verified; configuration and mounting capabilities have not been tested."
        ) % {
            "path": assessment.path,
            "version": assessment.version,
            "state": state_text(assessment.state, self._),
            "architecture": assessment.architecture,
            "checked": assessment.checked_at,
            "hash": assessment.sha256,
            "ownership": self._("Application-assisted external installation")
            if assessment.ownership == "app_assisted"
            else self._("External installation"),
        } + (
            "\n" + issue_text(assessment.issue, self._)
            if assessment.issue != Issue.NONE
            else ""
        )

    def _candidate(self) -> Assessment | None:
        row = self.frame.rclone_list.GetFirstSelected()
        if row < 0:
            return None
        identity = self.frame.rclone_list.GetItemData(row)
        return self.candidates[identity] if identity < len(self.candidates) else None

    def _row(self, event: wx.Event | None) -> None:
        candidate = self._candidate()
        self.frame.buttons["select"].Enable(
            not self.busy
            and not self.closing
            and candidate is not None
            and candidate.state == State.READY
        )

    def _review(self, event: wx.Event | None) -> None:
        self.frame.details.SetValue(self.describe(self._candidate()))

    def _context(self, event: wx.ContextMenuEvent) -> None:
        position = event.GetPosition()
        table = self.frame.rclone_list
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
            use = menu.Append(wx.ID_ANY, self._("Use selected rclone"))
            menu.Enable(item.GetId(), self._candidate() is not None)
            candidate = self._candidate()
            menu.Enable(
                use.GetId(),
                not self.busy
                and candidate is not None
                and candidate.state == State.READY,
            )
            menu.Bind(wx.EVT_MENU, self._review, id=item.GetId())
            menu.Bind(wx.EVT_MENU, self.select, id=use.GetId())
            table.PopupMenu(menu)
        finally:
            menu.Destroy()
            table.SetFocus()

    def browse(self, event: wx.Event) -> None:
        dialog = wx.FileDialog(
            self.frame,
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
            self.frame.rclone_list.SetFocus()

    def select(self, event: wx.Event) -> None:
        candidate = self._candidate()
        if candidate is not None:
            self.submit(
                lambda: self.service.select(candidate.path),
                self.selected_result,
                "selection",
            )

    def selected_result(self, assessment: Assessment) -> None:
        self.selected = assessment
        self.frame.details.SetValue(self.describe(assessment))

    def save(self, event: wx.Event) -> None:
        language = list(Language)[self.frame.language.GetSelection()]
        self.submit(
            lambda: self.service.language(language),
            lambda settings: self.frame.SetStatusText(
                self._("Preferences saved. Close and reopen to apply the language.")
            ),
            "preferences",
        )

    def render_activity(self) -> None:
        self.frame.activity_text.ChangeValue(
            "\n\n".join(
                f"{self.frame.translation.time(item.timestamp)}  {activity_text(item.code, self._)}"
                + (
                    "\n" + issue_text(item.issue, self._)
                    if item.issue != Issue.NONE
                    else ""
                )
                for item in self.events
            )
        )

    def error(self, issue: Issue) -> None:
        focus = wx.Window.FindFocus()
        show_error(
            self.frame,
            self._("Error"),
            issue_text(issue, self._),
            self._("Safe diagnostic code: %(code)s") % {"code": issue.value},
            self._("Details"),
        )
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()

    def help(self, event: wx.Event) -> None:
        show_error(
            self.frame,
            self._("Help"),
            self._(
                "Select an installed rclone executable and check dependencies. Use Preferences to save the interface language. Activity keeps recent results and errors."
            ),
            self._(
                "F5 / Ctrl+R: check again\nCtrl+L: Activity\nCtrl+,: Preferences\nShift+F10 / Menu key: row actions\nEnter: review details\nAlt+F4: close"
            ),
            self._("Keyboard shortcuts"),
        )

    def _close(self, event: wx.CloseEvent) -> None:
        self.closing = True
        self.cancel.set()
        if self.installations:
            self.installations.cancel.set()
        if self.busy and event.CanVeto():
            event.Veto()
            self.frame.SetStatusText(
                self._("Closing; waiting for the current check to stop...")
            )
            return
        self._dispose()

    def _dispose(self) -> None:
        self.timer.Stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.frame.Destroy()
