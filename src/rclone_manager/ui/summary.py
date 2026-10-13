"""Wrapping native status text, without adding an edit role or a tab stop."""

import wx


class Summary(wx.StaticText):
    def __init__(self, parent: wx.Window, text: str = "") -> None:
        super().__init__(parent, label=text, style=wx.ST_NO_AUTORESIZE)
        self.text = text
        self.width = 0
        self.SetMinSize((1, -1))
        self.Show(bool(text))
        self.Bind(wx.EVT_SIZE, self._resize)

    def set_text(self, text: str) -> None:
        self.text = text
        self.Show(bool(text))
        self._wrap(max(self.GetClientSize().width, 1))

    def _wrap(self, width: int) -> None:
        self.width = width
        self.SetLabel(self.text)
        self.Wrap(width)
        self.GetParent().Layout()

    def _resize(self, event: wx.SizeEvent) -> None:
        width = event.GetSize().width
        if width > 1 and width != self.width:
            self._wrap(width)
        event.Skip()
