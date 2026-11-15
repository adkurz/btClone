"""Native provider search over the selected rclone's catalog."""

from collections.abc import Callable

import wx

from btclone.domain.remotes import Provider


class ProviderPicker(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        providers: tuple[Provider, ...],
        description: Callable[[Provider], str],
        _: Callable[[str], str],
        *,
        selected: Provider | None = None,
    ) -> None:
        super().__init__(
            parent,
            title=_("Choose remote type"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.entries = tuple(
            (provider, f"{provider.name} — {description(provider)}")
            for provider in providers
        )
        self.matches: tuple[Provider, ...] = ()
        layout = wx.BoxSizer(wx.VERTICAL)
        search_label = _("Search by provider &name or abbreviation")
        layout.Add(wx.StaticText(self, label=search_label), 0, wx.LEFT | wx.TOP, 12)
        self.search = wx.TextCtrl(self)
        layout.Add(self.search, 0, wx.EXPAND | wx.ALL, 12)
        list_label = _("Available &providers")
        layout.Add(wx.StaticText(self, label=list_label), 0, wx.LEFT, 12)
        self.providers = wx.ListBox(self)
        layout.Add(self.providers, 1, wx.EXPAND | wx.ALL, 12)
        self.empty = wx.StaticText(self, label=_("No matching providers."))
        layout.Add(self.empty, 0, wx.LEFT | wx.RIGHT, 12)
        layout.Add(
            wx.StaticText(
                self, label=_("Untranslated descriptions appear in English.")
            ),
            0,
            wx.LEFT | wx.RIGHT,
            12,
        )
        layout.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 12)
        self.SetSizer(layout)
        self.SetSize(self.FromDIP((640, 480)))
        self.SetMinSize(self.FromDIP((480, 340)))
        self.CentreOnParent()
        self.ok = self.FindWindowById(wx.ID_OK)
        self.search.Bind(wx.EVT_TEXT, self.filter)
        self.providers.Bind(wx.EVT_LISTBOX_DCLICK, self.accept)
        self.Bind(wx.EVT_BUTTON, self.accept, id=wx.ID_OK)
        self.filter()
        if selected is not None and selected in self.matches:
            self.providers.SetSelection(self.matches.index(selected))
        self.search.SetFocus()

    @property
    def selected(self) -> Provider | None:
        index = self.providers.GetSelection()
        return self.matches[index] if index != wx.NOT_FOUND else None

    def filter(self, event: wx.CommandEvent | None = None) -> None:
        selected = self.selected
        query = self.search.GetValue().strip().casefold()
        matching = [
            (p, label) for p, label in self.entries if query in label.casefold()
        ]
        self.matches = tuple(provider for provider, _label in matching)
        self.providers.Set([label for _provider, label in matching])
        if self.matches:
            self.providers.SetSelection(
                self.matches.index(selected)
                if selected is not None and selected in self.matches
                else 0
            )
        self.ok.Enable(bool(self.matches))
        self.empty.Show(not self.matches)
        self.Layout()

    def accept(self, event: wx.CommandEvent) -> None:
        if self.selected is not None:
            self.EndModal(wx.ID_OK)
