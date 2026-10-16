"""Native failure diagnostics retain state but never field values or titles."""

import pytest
import wx
from native_focus_helpers import focus_state
from test_native import app as app


@pytest.mark.native
@pytest.mark.parametrize("disabled", [False, True])
def test_focus_diagnostics_preserve_native_state_without_private_text(app, disabled):
    private = "Disposable-focus-diagnostic-private-value"
    frame = wx.Frame(None, title=private)
    panel = wx.Panel(frame)
    layout = wx.BoxSizer(wx.VERTICAL)
    layout.Add(wx.StaticText(panel, label="Diagnostic input"))
    field = wx.TextCtrl(panel, value=private, style=wx.TE_PASSWORD)
    layout.Add(field)
    panel.SetSizerAndFit(layout)
    frame.SetClientSize(panel.GetBestSize())
    frame.Show()
    app.Yield()
    try:
        field.SetFocus()
        frame.Enable(not disabled)
        before = wx.Window.FindFocus()
        snapshot = focus_state(field)
        assert snapshot["main_thread"]
        assert snapshot["expected"][0]["class"] == "TextCtrl"
        assert snapshot["expected"][-1]["enabled"] == (not disabled)
        assert snapshot["expected"][-1]["native_enabled"] == (not disabled)
        assert snapshot["expected"][-1]["native_visible"]
        assert private not in repr(snapshot)
        assert wx.Window.FindFocus() == before
        assert frame.IsEnabled() == (not disabled)
    finally:
        frame.Enable()
        frame.Destroy()
        app.Yield()
