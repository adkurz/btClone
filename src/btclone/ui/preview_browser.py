"""Search/filter preview rows through the serialized application worker."""

import wx

from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewQuery,
    PreviewSide,
    PreviewType,
)
from btclone.ui.dialogs import show_details
from btclone.ui.preview_table import PreviewTable
from btclone.ui.preview_text import action_text, entry_details


class PreviewBrowser(wx.Panel):
    """A fixed preview can be browsed after expiry without granting authority."""

    def __init__(self, parent, controller, run) -> None:
        super().__init__(parent)
        self.controller, self.run, self._ = controller, run, controller._
        self.alive, self.loading, self.generation = True, False, 0
        self.query = PreviewQuery()
        self.pending = {0}
        self.error = False
        self.ready = False
        _ = self._
        layout = wx.BoxSizer(wx.VERTICAL)
        filters = wx.FlexGridSizer(cols=2, vgap=6, hgap=8)
        filters.AddGrowableCol(1)

        # Keep mnemonic labels directly before their native focus targets.
        def add(caption, make):
            filters.Add(wx.StaticText(self, label=caption), 0, wx.ALIGN_CENTER_VERTICAL)
            field = make()
            filters.Add(field, 1, wx.EXPAND)
            return field

        self.search = add(_("Search &names and paths"), lambda: wx.TextCtrl(self))
        self.search.SetMaxLength(1024)
        self.actions = (None, *PreviewAction)
        self.action = add(
            _("&Action"),
            lambda: wx.Choice(
                self,
                choices=[_("All actions"), *(action_text(a, _) for a in PreviewAction)],
            ),
        )
        self.kinds = (None, *PreviewType)
        self.kind = add(
            _("Item &type"),
            lambda: wx.Choice(
                self, choices=[_("Files and directories"), _("Files"), _("Directories")]
            ),
        )
        self.sides = (None, *PreviewSide)
        self.side = add(
            _("Changes &on"),
            lambda: wx.Choice(
                self,
                choices=[_("Source and destination"), _("Source"), _("Destination")],
            ),
        )
        self.sorts = ("name", "path", "side", "action", "kind")
        self.sort = add(
            _("Sort &by"),
            lambda: wx.Choice(
                self,
                choices=[
                    _("Name"),
                    _("Relative path"),
                    _("Changes on"),
                    _("Action"),
                    _("Type"),
                ],
            ),
        )
        self.direction = add(
            _("Sort ord&er"),
            lambda: wx.Choice(self, choices=[_("Ascending"), _("Descending")]),
        )
        for field in (self.action, self.kind, self.side, self.sort, self.direction):
            field.SetSelection(0)
            field.Bind(wx.EVT_CHOICE, self.filter)
        layout.Add(filters, 0, wx.EXPAND | wx.BOTTOM, 8)
        layout.Add(wx.StaticText(self, label=_("&Planned changes")), 0, wx.BOTTOM, 4)
        self.table = PreviewTable(
            self,
            _,
            self.request,
            controller.view.translation.language,
            controller.view.size_unit,
        )
        layout.Add(self.table, 1, wx.EXPAND)
        layout.Add(wx.StaticText(self, label=_("Displayed c&hanges")), 0, wx.TOP, 6)
        self.count = wx.TextCtrl(
            self, value=_("Loading..."), style=wx.TE_READONLY | wx.TE_MULTILINE
        )
        self.count.SetMinSize(self.FromDIP((-1, 48)))
        layout.Add(self.count, 0, wx.EXPAND)
        self.details = wx.Button(self, label=_("Item &details"))
        self.details.Enable(False)
        self.ready = False
        layout.Add(self.details, 0, wx.TOP, 6)
        self.SetSizer(layout)
        self.search.Bind(wx.EVT_TEXT, self.filter)
        self.table.Bind(wx.EVT_LIST_ITEM_SELECTED, self.selected)
        self.table.Bind(wx.EVT_LIST_ITEM_DESELECTED, self.selected)
        self.table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.show_details)
        self.table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self.details.Bind(wx.EVT_BUTTON, self.show_details)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.fetch, self.timer)
        self.timer.Start(100)
        self.due = 0.0

    def filter(self, event=None) -> None:
        import time

        self.query = PreviewQuery(
            self.search.GetValue(),
            self.actions[self.action.GetSelection()],
            self.kinds[self.kind.GetSelection()],
            self.sides[self.side.GetSelection()],
            self.sorts[self.sort.GetSelection()],
            self.direction.GetSelection() == 1,
        )
        self.generation += 1
        self.ready = False
        self.table.reset()
        self.pending = {0}
        self.details.Enable(False)
        self.count.ChangeValue(self._("Loading..."))
        self.due = time.monotonic() + 0.3

    def request(self, offset: int) -> bool:
        if len(self.pending) < 8:
            self.pending.add(offset)
            return True
        return False

    def fetch(self, event=None) -> None:
        import time

        owner = self.controller.owner
        if (
            not self.alive
            or self.error
            or self.loading
            or not self.pending
            or owner.busy
            or owner.closing
            or time.monotonic() < self.due
        ):
            return
        offset = min(self.pending)
        self.pending.remove(offset)
        generation, query = self.generation, self.query
        self.loading = True

        def loaded(page):
            self.loading = False
            if not self.alive or generation != self.generation:
                return
            self.table.accept(page)
            self.ready = True
            self.error = not page.complete
            message = self._("%(shown)s of %(total)s preview entries") % {
                "shown": page.filtered,
                "total": page.total,
            }
            if not page.complete:
                message += "\n" + self._(
                    "Incomplete preview. Starting is unavailable; create a new preview."
                )
            self.count.ChangeValue(message)
            self.selected()

        def failed(issue):
            self.loading = False
            if self.alive:
                self.error = True
                self.count.ChangeValue(
                    self._(
                        "The preview list could not be read. Create a new preview before starting."
                    )
                )

        owner.submit(
            lambda: self.controller.service.preview_page(
                self.run.run_id, query, offset
            ),
            loaded,
            "transfer",
            failed=failed,
            background=True,
        )

    def selected(self, event=None) -> None:
        self.details.Enable(self.table.entry(self.table.GetFirstSelected()) is not None)

    def show_details(self, event=None) -> None:
        entry = self.table.entry(self.table.GetFirstSelected())
        if entry:
            show_details(
                self,
                self._("Planned change details"),
                entry_details(entry, self.run, self._),
            )

    def context(self, event) -> None:
        position = event.GetPosition()
        row = (
            self.table.GetFocusedItem()
            if position == wx.DefaultPosition
            else self.table.HitTest(self.table.ScreenToClient(position))[0]
        )
        if row >= 0:
            previous = self.table.GetFirstSelected()
            if previous >= 0:
                self.table.Select(previous, False)
            self.table.Select(row)
            self.table.Focus(row)
        menu = wx.Menu()
        try:
            self.table.SetFocus()
            item = menu.Append(wx.ID_ANY, self._("Item &details"))
            item.Enable(row >= 0 and self.table.entry(row) is not None)
            menu.Bind(wx.EVT_MENU, self.show_details, id=item.GetId())
            self.table.PopupMenu(menu)
        finally:
            menu.Destroy()
            self.table.SetFocus()

    def stop(self) -> None:
        self.alive = False
        self.table.alive = False
        self.timer.Stop()
