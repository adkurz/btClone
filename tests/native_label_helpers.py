"""Check native label association prerequisites, without claiming NVDA output."""

import ctypes

import wx

from btclone.infrastructure import live_region


def assert_native_label(control: wx.Window) -> wx.StaticText:
    """Require a nonempty static label immediately before a same-parent control."""
    siblings = list(control.GetParent().GetChildren())
    index = siblings.index(control)
    assert index > 0
    label = siblings[index - 1]
    assert isinstance(label, wx.StaticText)
    assert label.GetLabelText()
    return label


def msaa_name_and_role(field: wx.Window) -> tuple[str | None, int]:
    """Read the native MSAA name and role exposed for CHILDID_SELF."""
    get_name = ctypes.WINFUNCTYPE(
        ctypes.c_long, live_region._Variant, ctypes.POINTER(ctypes.c_void_p)
    )(10, "get_accName")
    get_role = ctypes.WINFUNCTYPE(
        ctypes.c_long, live_region._Variant, ctypes.POINTER(live_region._Variant)
    )(13, "get_accRole")
    accessible = ctypes.c_void_p()
    role = live_region._Variant()
    name = ctypes.c_void_p()
    with live_region._com_apartment():
        live_region._check_hresult(
            live_region._accessible_from_window(
                field.GetHandle(),
                live_region._OBJID_CLIENT,
                ctypes.byref(live_region._IID_ACCESSIBLE),
                ctypes.byref(accessible),
            )
        )
        try:
            child = live_region._Variant(vt=live_region._VT_I4)
            live_region._check_hresult(get_name(accessible, child, ctypes.byref(name)))
            live_region._check_hresult(get_role(accessible, child, ctypes.byref(role)))
            assert role.vt == live_region._VT_I4
            return (ctypes.wstring_at(name) if name else None, role.value.lVal)
        finally:
            live_region._free_bstr(name)
            live_region._release(accessible)
