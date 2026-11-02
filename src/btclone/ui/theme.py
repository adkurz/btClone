"""Use the same native wxPython appearance selection as btText."""

import wx

from btclone.domain.models import Appearance


def apply_to_app(app: wx.App, appearance: Appearance = Appearance.SYSTEM) -> None:
    """Request the saved native appearance before creating any windows.

    wx owns system colours, native controls and high-contrast handling. Changes
    are deliberately applied only at startup, as in btText.
    """
    app.SetAppearance(
        {
            Appearance.SYSTEM: wx.PyApp.Appearance.System,
            Appearance.LIGHT: wx.PyApp.Appearance.Light,
            Appearance.DARK: wx.PyApp.Appearance.Dark,
        }[appearance]
    )
