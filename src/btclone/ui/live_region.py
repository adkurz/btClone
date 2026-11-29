"""Reusable native status label with polite screen-reader announcements."""

from logging import getLogger

import wx

from btclone.infrastructure import live_region
from btclone.ui.summary import Summary

_logger = getLogger(__name__)


class _StatusAccessible(wx.Accessible):
    def GetName(self, childId: int) -> tuple[wx.AccStatus, str]:
        if childId == 0:
            return wx.ACC_OK, self.GetWindow().GetLabelText()
        return wx.ACC_NOT_IMPLEMENTED, ""


class LiveRegion(Summary):
    """Show nonempty status text and announce each change on the GUI thread."""

    def __init__(self, parent: wx.Window) -> None:
        super().__init__(parent)
        self._hwnd = self.GetHandle()
        # UIA can bridge an app-owned MSAA object to a notification provider.
        self.SetAccessible(_StatusAccessible(self))
        self._registered = False
        try:
            live_region.register(self._hwnd)
        except OSError:
            _logger.warning("Windows could not register the accessibility live region")
        else:
            self._registered = True
            self.Bind(wx.EVT_WINDOW_DESTROY, self._unregister)

    def set_text(self, text: str) -> None:
        """Update the native label before notifying assistive technology."""
        if text == self.text:
            return
        super().set_text(text)
        if text and self.IsShownOnScreen():
            try:
                # NVDA can filter ordinary live region events from Win32 proxies.
                live_region.announce_text(self._hwnd, text)
            except OSError:
                _logger.warning("Windows could not send the accessibility notification")
                if self._registered:
                    live_region.announce_change(self._hwnd)

    def _unregister(self, event: wx.WindowDestroyEvent) -> None:
        if event.GetEventObject() is self:
            self._registered = False
            try:
                live_region.unregister(self._hwnd)
            except OSError:
                _logger.warning("Windows could not clear the accessibility live region")
        event.Skip()
