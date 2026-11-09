"""Coordinate native hotkey registration, preferences and window lifetime."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import wx

from btclone.domain.hotkeys import Hotkey
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.activity import Activity
from btclone.infrastructure.hotkeys import WindowHotkey
from btclone.ui.messages import issue_text

if TYPE_CHECKING:
    from btclone.ui.desktop import DesktopIntegration


class DesktopHotkey:
    def __init__(self, desktop: DesktopIntegration) -> None:
        self.desktop = desktop
        self.owner = desktop.owner
        self.binding = WindowHotkey(self.owner.frame.GetHandle())
        self.issue = Issue.NONE
        self.owner.frame.Bind(wx.EVT_HOTKEY, self.pressed)
        self.owner.frame.Bind(wx.EVT_WINDOW_DESTROY, self.destroyed)
        if self.prepare(self.owner.service.settings.toggle_window_hotkey):
            self.commit()

    def report(self, issue: Issue) -> None:
        if issue != Issue.NONE and issue != self.issue:
            # Reviewable in-memory history; durable file writes stay on workers.
            self.owner.events.append(Activity(datetime.now(UTC), "desktop", issue))
            self.owner.render_activity()
        self.issue = issue
        text = issue_text(issue, self.owner._) if issue != Issue.NONE else ""
        self.owner.frame.preferences_window.hotkey.status.set_text(text)
        if text:
            self.owner.frame.SetStatusText(text)

    def render(self) -> None:
        self.owner.frame.preferences_window.repair = self.issue != Issue.NONE
        if self.issue != Issue.NONE:
            self.owner.frame.preferences_window.hotkey.status.set_text(
                issue_text(self.issue, self.owner._)
            )

    def prepare(self, value: str) -> bool:
        try:
            hotkey = Hotkey.parse(value)
        except ValueError:
            self.report(Issue.HOTKEY_INVALID)
            view = self.owner.frame.preferences_window
            if view.IsModal():
                view.show_shortcuts()
            return False
        try:
            self.binding.prepare(hotkey)
        except OperationError as exc:
            self.report(exc.issue)
            view = self.owner.frame.preferences_window
            if view.IsModal():
                view.show_shortcuts()
            return False
        self.report(Issue.NONE)
        return True

    def commit(self) -> None:
        try:
            self.binding.commit()
        except OperationError as exc:
            self.report(exc.issue)

    def rollback(self) -> None:
        try:
            self.binding.rollback()
        except OperationError as exc:
            self.report(exc.issue)

    def pressed(self, event: wx.KeyEvent) -> None:
        active = self.binding.active
        if self.owner.closing or not active or event.GetId() != active[0]:
            return
        view = self.owner.frame.preferences_window
        if view.IsModal() and view.hotkey.recording:
            view.hotkey.captured(active[1])
            return
        if self.owner.frame.IsShown() and not self.owner.frame.IsIconized():
            self.desktop.hide()
        else:
            self.desktop.restore()

    def destroyed(self, event: wx.WindowDestroyEvent) -> None:
        if event.GetEventObject() == self.owner.frame:
            try:
                self.binding.close()
            except OperationError as exc:
                # HWND destruction releases any remaining registrations. Retain
                # the safe error code without opening a dialog during teardown.
                self.issue = exc.issue
        event.Skip()
