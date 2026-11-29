"""Annotate HWND-based text as a polite Windows UI Automation live region."""

import ctypes
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from uuid import UUID

from winerror import RPC_E_CHANGED_MODE

# Windows SDK winuser.h, oleacc.h and UIAutomationCore.h.
_OBJID_CLIENT = -4
_CHILDID_SELF = 0
_NOTIFICATION_KIND_OTHER = 4
_NOTIFICATION_CURRENT_THEN_MOST_RECENT = 4
_EVENT_OBJECT_LIVEREGIONCHANGED = 0x8019
_LIVE_SETTING_POLITE = 1
_VT_I4 = 3
_COINIT_APARTMENTTHREADED = 2
_CLSCTX_INPROC_SERVER = 1


class _Guid(ctypes.Structure):
    _fields_ = (
        ("data1", wintypes.DWORD),
        ("data2", wintypes.WORD),
        ("data3", wintypes.WORD),
        ("data4", wintypes.BYTE * 8),
    )


class _VariantValue(ctypes.Union):
    # VARIANT also has a two-pointer record member and 64-bit scalar members.
    _fields_ = (
        ("lVal", wintypes.LONG),
        ("record", ctypes.c_void_p * 2),
        ("wide", ctypes.c_int64),
    )


class _Variant(ctypes.Structure):
    _fields_ = (
        ("vt", wintypes.WORD),
        ("reserved", wintypes.WORD * 3),
        ("value", _VariantValue),
    )


_CLSID_ACC_PROP_SERVICES = _Guid.from_buffer_copy(
    UUID("b5f8350b-0548-48b1-a6ee-88bd00b4a5e7").bytes_le
)
_IID_ACC_PROP_SERVICES = _Guid.from_buffer_copy(
    UUID("6e26e776-04f0-495d-80e4-3330352e3169").bytes_le
)
_IID_ACCESSIBLE = _Guid.from_buffer_copy(
    UUID("618736e0-3c3d-11cf-810c-00aa00389b71").bytes_le
)
_LIVE_SETTING_PROPERTY = _Guid.from_buffer_copy(
    UUID("c12bcd8e-2a8e-4950-8ae7-3625111d58eb").bytes_le
)

_ole32 = ctypes.WinDLL("ole32")
_initialize = _ole32.CoInitializeEx
_initialize.argtypes = (ctypes.c_void_p, wintypes.DWORD)
_initialize.restype = wintypes.LONG
_uninitialize = _ole32.CoUninitialize
_uninitialize.argtypes = ()
_uninitialize.restype = None
_create = _ole32.CoCreateInstance
_create.argtypes = (
    ctypes.POINTER(_Guid),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(_Guid),
    ctypes.POINTER(ctypes.c_void_p),
)
_create.restype = wintypes.LONG

# ctypes supplies the COM 'this' argument when calling a vtable method.
_release = ctypes.WINFUNCTYPE(wintypes.ULONG)(2, "Release")
_set_hwnd_prop = ctypes.WINFUNCTYPE(
    wintypes.LONG, wintypes.HWND, wintypes.DWORD, wintypes.DWORD, _Guid, _Variant
)(6, "SetHwndProp")
_clear_hwnd_props = ctypes.WINFUNCTYPE(
    wintypes.LONG,
    wintypes.HWND,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(_Guid),
    ctypes.c_int,
)(9, "ClearHwndProps")
_notify = ctypes.WinDLL("user32").NotifyWinEvent
_notify.argtypes = (wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG)
_notify.restype = None

_accessible_from_window = ctypes.WinDLL("oleacc").AccessibleObjectFromWindow
_accessible_from_window.argtypes = (
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.POINTER(_Guid),
    ctypes.POINTER(ctypes.c_void_p),
)
_accessible_from_window.restype = wintypes.LONG
_uia_core = ctypes.WinDLL("UIAutomationCore")
_provider_from_accessible = _uia_core.UiaProviderFromIAccessible
_provider_from_accessible.argtypes = (
    ctypes.c_void_p,
    wintypes.LONG,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
)
_provider_from_accessible.restype = wintypes.LONG
_raise_notification = _uia_core.UiaRaiseNotificationEvent
_raise_notification.argtypes = (
    ctypes.c_void_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_void_p,
)
_raise_notification.restype = wintypes.LONG
_oleaut32 = ctypes.WinDLL("oleaut32")
_alloc_bstr = _oleaut32.SysAllocString
_alloc_bstr.argtypes = (wintypes.LPCWSTR,)
_alloc_bstr.restype = ctypes.c_void_p
_free_bstr = _oleaut32.SysFreeString
_free_bstr.argtypes = (ctypes.c_void_p,)
_free_bstr.restype = None


def _check_hresult(result: int) -> None:
    if result < 0:
        raise ctypes.WinError(result)


@contextmanager
def _com_apartment() -> Iterator[None]:
    apartment = _initialize(None, _COINIT_APARTMENTTHREADED)
    if apartment != RPC_E_CHANGED_MODE:
        _check_hresult(apartment)
    try:
        yield
    finally:
        # RPC_E_CHANGED_MODE means COM was already initialized by the caller.
        if apartment >= 0:
            _uninitialize()


@contextmanager
def _property_services() -> Iterator[ctypes.c_void_p]:
    with _com_apartment():
        services = ctypes.c_void_p()
        _check_hresult(
            _create(
                ctypes.byref(_CLSID_ACC_PROP_SERVICES),
                None,
                _CLSCTX_INPROC_SERVER,
                ctypes.byref(_IID_ACC_PROP_SERVICES),
                ctypes.byref(services),
            )
        )
        try:
            yield services
        finally:
            _release(services)


def register(hwnd: int) -> None:
    """Annotate the native label's client object on its owning GUI thread."""
    setting = _Variant(vt=_VT_I4, value=_VariantValue(lVal=_LIVE_SETTING_POLITE))
    with _property_services() as services:
        _check_hresult(
            _set_hwnd_prop(
                services,
                hwnd,
                _OBJID_CLIENT,
                _CHILDID_SELF,
                _LIVE_SETTING_PROPERTY,
                setting,
            )
        )


def unregister(hwnd: int) -> None:
    """Clear the annotation before the native label is destroyed."""
    with _property_services() as services:
        _check_hresult(
            _clear_hwnd_props(
                services,
                hwnd,
                _OBJID_CLIENT,
                _CHILDID_SELF,
                ctypes.byref(_LIVE_SETTING_PROPERTY),
                1,
            )
        )


def announce_change(hwnd: int) -> None:
    """Signal a change after the native label exposes the new text."""
    _notify(_EVENT_OBJECT_LIVEREGIONCHANGED, hwnd, _OBJID_CLIENT, _CHILDID_SELF)


@contextmanager
def _bstr(value: str) -> Iterator[int]:
    pointer: int | None = _alloc_bstr(value)
    if not pointer:
        raise OSError("Windows could not allocate the UIA notification string")
    try:
        yield pointer
    finally:
        _free_bstr(pointer)


def announce_text(hwnd: int, text: str) -> None:
    """Send a noninterruptive UIA notification from the HWND's MSAA object."""
    with _com_apartment():
        accessible = ctypes.c_void_p()
        _check_hresult(
            _accessible_from_window(
                hwnd,
                _OBJID_CLIENT,
                ctypes.byref(_IID_ACCESSIBLE),
                ctypes.byref(accessible),
            )
        )
        provider = ctypes.c_void_p()
        try:
            _check_hresult(
                _provider_from_accessible(
                    accessible, _CHILDID_SELF, 0, ctypes.byref(provider)
                )
            )
            try:
                with (
                    _bstr(text) as message,
                    _bstr(f"btclone.live-region.{hwnd}") as activity,
                ):
                    _check_hresult(
                        _raise_notification(
                            provider,
                            _NOTIFICATION_KIND_OTHER,
                            _NOTIFICATION_CURRENT_THEN_MOST_RECENT,
                            message,
                            activity,
                        )
                    )
            finally:
                _release(provider)
        finally:
            _release(accessible)
