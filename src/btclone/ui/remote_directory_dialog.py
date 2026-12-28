"""Keyboard-first, single-level selection on a named rclone remote."""

from concurrent.futures import Future
from dataclasses import replace

import wx

from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneResponseError
from btclone.domain.remote_directory import (
    Direction,
    Directory,
    Navigation,
    checked_path,
    child,
    parent,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.dialogs import show_details
from btclone.ui.directory_controls import DirectoryList, failure_details, folder_prompt
from btclone.ui.directory_picker import DirectoryWorker, Request
from btclone.ui.live_region import LiveRegion
from btclone.ui.summary import Summary


class DirectoryDialog(wx.Dialog):
    def __init__(
        self,
        owner: wx.Window,
        translation: Translation,
        worker: DirectoryWorker,
        title: str,
        initial: str,
        *,
        transfer: bool,
    ) -> None:
        self._ = _ = translation.gettext
        self.translation = translation
        self.worker, self.transfer = worker, transfer
        self.navigation = Navigation()
        self._path_edited = False
        self._filter_edited = False
        self.result = ""
        self.remote = worker.session.remote.name
        super().__init__(
            owner,
            title=_("%(action)s – %(remote)s")
            % {"action": title.removesuffix("..."), "remote": self.remote},
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        box = wx.BoxSizer(wx.VERTICAL)
        self.SetSizer(box)

        def row() -> wx.BoxSizer:
            line = wx.BoxSizer(wx.HORIZONTAL)
            box.Add(line, 0, wx.EXPAND | wx.ALL, 6)
            return line

        def button(line, label, action):
            control = wx.Button(self, label=label)
            control.Bind(wx.EVT_BUTTON, lambda event: action())
            line.Add(control, 0, wx.RIGHT, 5)
            return control

        box.Add(
            wx.StaticText(self, label=_("Current &directory")), 0, wx.LEFT | wx.TOP, 8
        )
        line = row()
        self.path = wx.TextCtrl(self, value=initial, style=wx.TE_PROCESS_ENTER)
        line.Add(self.path, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        self.path.Bind(wx.EVT_TEXT_ENTER, lambda event: self.open_path())
        button(line, _("&Open"), self.open_path)
        line = row()
        self.back = button(line, _("&Back"), lambda: self.history(Direction.BACK))
        self.forward = button(
            line, _("For&ward"), lambda: self.history(Direction.FORWARD)
        )
        self.up = button(line, _("&Parent directory"), self.go_up)
        button(line, _("&Root directory"), self.root)
        self.filter_label = wx.StaticText(self, label=_("&Filter directories"))
        box.Add(self.filter_label, 0, wx.LEFT, 8)
        self.filter = wx.TextCtrl(self, style=wx.TE_PROCESS_ENTER)
        box.Add(self.filter, 0, wx.EXPAND | wx.ALL, 6)
        self.filter.Bind(wx.EVT_TEXT, self.filter_edited)
        self.filter.Bind(wx.EVT_TEXT_ENTER, lambda event: self.table.SetFocus())
        box.Add(wx.StaticText(self, label=_("D&irectories")), 0, wx.LEFT, 8)
        self.table = DirectoryList(self, _)
        box.Add(self.table, 1, wx.EXPAND | wx.ALL, 6)
        self.table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda event: self.open_child())
        self.table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        # Keep the loaded count available for review outside the live region.
        self.count = Summary(self)
        box.Add(self.count, 0, wx.EXPAND | wx.ALL, 6)
        self.status = LiveRegion(self)
        box.Add(self.status, 0, wx.EXPAND | wx.ALL, 6)
        line = row()
        self.new = button(line, _("&New folder..."), self.new_folder)
        button(line, _("R&efresh"), self.refresh)
        self.stop = button(line, _("Stop &loading"), self.interrupt)
        line = row()
        line.AddStretchSpacer()
        self.select = button(line, _("&Select current directory"), self.accept)
        button(line, _("C&ancel"), self.dismiss)
        self.SetEscapeId(wx.ID_NONE)
        self.Bind(wx.EVT_CLOSE, lambda event: self.dismiss())
        self.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.SetMinSize(self.FromDIP((570, 420)))
        self.SetSize(self.FromDIP((670, 510)))
        self.CentreOnParent()
        self.table.SetFocus()
        self.path.Bind(wx.EVT_TEXT, self.path_edited)
        self.update_actions()
        wx.CallAfter(self.open_path)

    def path_edited(self, event: wx.CommandEvent) -> None:
        self._path_edited = True
        self.update_actions()

    def filter_edited(self, event: wx.CommandEvent) -> None:
        self._filter_edited = True
        self.count.set_text("")
        self.render(self.table.selected(), filtering=True)

    def update_actions(self) -> None:
        current = self.navigation.current
        idle = (
            not self.worker.active
            and not self.worker.closing
            and self.path.GetValue() == self.location()
        )
        self.select.Enable(bool(current and idle))
        self.new.Enable(bool(current and idle and current.can_create))
        self.stop.Enable(
            bool(
                self.worker.active
                and not self.worker.active.create
                and not self.worker.stopping
            )
        )
        self.back.Enable(bool(self.navigation.back))
        self.forward.Enable(bool(self.navigation.forward))
        self.up.Enable(self.location() not in ("", "/"))

    def location(self) -> str:
        current = self.navigation.current
        return current.path if current else self.path.GetValue()

    def open_path(self) -> None:
        if self and not self.worker.closing:
            self.load(Request(self.path.GetValue(), from_field=True))

    def go_up(self) -> None:
        path = self.location()
        self.load(Request(parent(path.rstrip("/") or path)))

    def root(self) -> None:
        self.load(
            Request(
                "/" if not self.transfer and self.location().startswith("/") else ""
            )
        )

    def refresh(self) -> None:
        self.load(Request(self.location(), refresh=True))

    def history(self, direction: Direction) -> None:
        visits = (
            self.navigation.back
            if direction == Direction.BACK
            else self.navigation.forward
        )
        if visits:
            self.load(Request(visits[-1].path, direction))

    def open_child(self) -> None:
        if self.navigation.current and (name := self.table.selected()):
            self.load(Request(child(self.location(), name)))

    def load(self, request: Request) -> None:
        if (
            self.worker.closing
            or self.worker.stopping
            or (self.worker.active and self.worker.active.create)
        ):
            return
        _ = self._
        try:
            path = checked_path(request.path, absolute=not self.transfer)
        except OperationError:
            show_details(
                self,
                _("Invalid directory"),
                _(
                    "Use forward slashes between folder names. Enter a path without a remote name or parent references."
                ),
                _=_,
            )
            return
        # Only the latest submitted navigation gets a completion. ChangeValue
        # does not emit EVT_TEXT, so later edits belong to the user.
        self._path_edited = self._filter_edited = False
        self.worker.load(replace(request, path=path), self.loaded)
        self.count.set_text("")
        self.status.set_text(
            _("Creating folder...") if request.create else _("Loading directory...")
        )
        self.update_actions()

    def interrupt(self) -> None:
        if self.stop.IsEnabled():
            self.worker.stop()
            self.status.set_text(self._("Stopping..."))
            self.update_actions()

    def loaded(self, request: Request, job: Future[Directory]) -> None:
        if not self or self.worker.closing:
            return
        _ = self._
        if self.worker.stopping:
            self.worker.stopping = False
            error = job.exception()
            if isinstance(error, OperationError) and error.issue == Issue.CLEANUP:
                self.finish(wx.ID_CANCEL, failure=error.issue)
                return
            if self.navigation.current and not self._path_edited:
                self.path.ChangeValue(self.location())
            self.status.set_text(_("Loading stopped."))
        elif failure := job.exception():
            self.failure(request, failure)
        else:
            directory = job.result()
            changed = not self.navigation.current or self.location() != directory.path
            focus = self.navigation.arrive(
                directory, self.table.selected(), request.direction
            )
            if not self._path_edited:
                self.path.ChangeValue(directory.path)
            if (changed or request.create) and not self._filter_edited:
                self.filter.ChangeValue("")
            self.render(request.create or focus, created=bool(request.create))
        self.update_actions()

    def failure(self, request: Request, error: BaseException) -> None:
        _ = self._
        if isinstance(error, OperationError) and error.issue == Issue.REMOTE_STALE:
            self.finish(wx.ID_CANCEL, failure=error.issue)
            return
        heading = _("Could not load the directory.")
        details = failure_details(error, _)
        if request.create:
            heading = _(
                "Folder creation could not be confirmed. Refresh the directory before trying again."
            )
        # A failed Open must leave the exact input available for correction,
        # even when the worker received a normalized path.
        if not request.from_field and not self._path_edited:
            self.path.ChangeValue(
                self.location() if self.navigation.current else request.path
            )
        if not self.navigation.current:
            details += "\n" + _("Try the parent directory or the root directory.")
        self.status.set_text(heading)
        show_details(
            self,
            heading,
            details,
            rclone_message=error.rclone_message
            if isinstance(error, RcloneResponseError)
            else "",
            _=_,
        )

    def render(
        self, selection: str, *, created: bool = False, filtering: bool = False
    ) -> None:
        _ = self._
        current = self.navigation.current
        if current is None:
            return
        query = self.filter.GetValue()
        self.table.render(current.names, query, selection)
        if self.worker.active:
            return
        messages = []
        if created:
            messages.append(_("Folder created."))
        count = len(self.table.rows)
        if count:
            summary = self.translation.catalog.ngettext(
                "%(count)d directory", "%(count)d directories", count
            ) % {"count": count}
            if filtering:
                messages.append(summary)
            else:
                self.count.set_text(summary)
        else:
            messages.append(
                _("No matching directories.") if query else _("No directories.")
            )
        if not current.can_create:
            messages.append(_("Creating empty folders is unavailable here."))
        self.status.set_text(" ".join(messages))

    def new_folder(self) -> None:
        if self.new.IsEnabled():
            path = self.location()
            name = folder_prompt(self, self.remote + ":" + path, self._)
            if name:
                self.load(Request(path, create=name))

    def context(self, event: wx.ContextMenuEvent) -> None:
        if not self.select.IsEnabled() or not self.table.target_context(event):
            return
        menu = wx.Menu()
        try:
            item = menu.Append(wx.ID_ANY, self._("Select this directory"))
            menu.Bind(wx.EVT_MENU, lambda event: self.accept(selected=True), item)
            self.table.PopupMenu(menu)
        finally:
            menu.Destroy()

    def accept(self, *, selected: bool = False) -> None:
        if self.select.IsEnabled():
            path = self.location()
            self.result = child(path, self.table.selected()) if selected else path
            self.finish(wx.ID_OK)

    def dismiss(self) -> None:
        self.finish(wx.ID_CANCEL)

    def finish(self, code: int, *, failure: Issue = Issue.NONE) -> None:
        if self.worker.closing:
            return
        if self.worker.active and self.worker.active.create:
            self.status.set_text(self._("Wait for folder creation to finish."))
            return
        self.status.set_text(self._("Closing directory selection..."))

        def closed(issue: Issue) -> None:
            if self and self.IsModal():
                if issue == Issue.NONE:
                    issue = failure
                if issue != Issue.NONE:
                    show_details(
                        self,
                        self._("Directory selection"),
                        failure_details(OperationError(issue), self._),
                        _=self._,
                    )
                self.EndModal(code if issue == Issue.NONE else wx.ID_CANCEL)

        self.worker.close(closed, accept=code == wx.ID_OK)
        self.update_actions()

    def key(self, event: wx.KeyEvent) -> None:
        key = event.GetKeyCode()
        focus = wx.Window.FindFocus()
        actions = {
            (wx.MOD_NONE, wx.WXK_ESCAPE): self.dismiss,
            (wx.MOD_NONE, wx.WXK_F5): self.refresh,
            (wx.MOD_ALT, wx.WXK_UP): self.go_up,
            (wx.MOD_ALT, wx.WXK_LEFT): lambda: self.history(Direction.BACK),
            (wx.MOD_ALT, wx.WXK_RIGHT): lambda: self.history(Direction.FORWARD),
            (wx.MOD_CONTROL, ord("F")): lambda: self.focus_text(self.filter),
            (wx.MOD_CONTROL, wx.WXK_HOME): self.root,
            (wx.MOD_CONTROL, wx.WXK_RETURN): self.accept,
            (wx.MOD_CONTROL | wx.MOD_SHIFT, ord("N")): self.new_folder,
        }
        if focus is self.table:
            actions[wx.MOD_NONE, wx.WXK_BACK] = self.go_up
            actions[wx.MOD_NONE, wx.WXK_RETURN] = self.open_child
        if action := actions.get((event.GetModifiers(), key)):
            action()
        else:
            event.Skip()

    @staticmethod
    def focus_text(field: wx.TextCtrl) -> None:
        field.SetFocus()
        field.SelectAll()
