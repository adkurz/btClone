"""Check native label association prerequisites, without claiming NVDA output."""

import wx


def assert_native_label(control: wx.Window) -> wx.StaticText:
    """Require a nonempty static label immediately before a same-parent control."""
    siblings = list(control.GetParent().GetChildren())
    index = siblings.index(control)
    assert index > 0
    label = siblings[index - 1]
    assert isinstance(label, wx.StaticText)
    assert label.GetLabelText()
    return label
