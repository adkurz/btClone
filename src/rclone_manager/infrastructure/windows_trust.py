"""Native Authenticode verification. Called only in a bounded helper process."""

import ctypes as c
import hashlib
import uuid
from ctypes import wintypes as w
from pathlib import Path


class GUID(c.Structure):
    _fields_ = [("raw", c.c_ubyte * 16)]


class FileInfo(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("path", w.LPCWSTR),
        ("handle", w.HANDLE),
        ("subject", c.c_void_p),
    ]


class TrustData(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("policy", c.c_void_p),
        ("sip", c.c_void_p),
        ("ui", w.DWORD),
        ("revocation", w.DWORD),
        ("choice", w.DWORD),
        ("file", c.POINTER(FileInfo)),
        ("state_action", w.DWORD),
        ("state", w.HANDLE),
        ("url", w.LPWSTR),
        ("flags", w.DWORD),
        ("context", w.DWORD),
        ("signature_settings", c.c_void_p),
    ]


class Certificate(c.Structure):
    _fields_ = [
        ("encoding", w.DWORD),
        ("data", c.POINTER(c.c_ubyte)),
        ("size", w.DWORD),
        ("info", c.c_void_p),
        ("store", w.HANDLE),
    ]


class ProviderCertificate(c.Structure):
    # Only the ABI prefix up to pCert is inspected; the provider owns all data.
    _fields_ = [("size", w.DWORD), ("certificate", c.POINTER(Certificate))]


def verify_signature(path: Path) -> dict[str, str | int]:
    """Verify chain, digest and revocation with normal timestamp handling.

    Revocation retrieval is permitted, but the parent kills this helper after a
    fixed deadline. Offline/unknown trust never falls back to weaker flags.
    WTD_LIFETIME_SIGNING_FLAG is deliberately absent: a valid trusted timestamp
    may preserve validity after the signing certificate's expiry.
    """
    trust = c.WinDLL("wintrust", use_last_error=True)
    crypt = c.WinDLL("crypt32", use_last_error=True)
    verify = trust.WinVerifyTrust
    verify.argtypes = [w.HWND, c.POINTER(GUID), c.POINTER(TrustData)]
    verify.restype = w.LONG
    action = GUID()
    action.raw[:] = uuid.UUID("00aac56b-cd44-11d0-8cc2-00c04fc295ee").bytes_le
    info = FileInfo(c.sizeof(FileInfo), str(path), None, None)
    data = TrustData()
    data.size = c.sizeof(data)
    data.ui, data.choice, data.revocation, data.state_action = 2, 1, 1, 1
    data.file = c.pointer(info)
    data.flags = 0x80  # WTD_REVOCATION_CHECK_CHAIN_EXCLUDE_ROOT
    result: dict[str, str | int] = {
        "status": -1,
        "publisher": "",
        "certificate_sha256": "",
    }
    try:
        status = int(verify(None, c.byref(action), c.byref(data))) & 0xFFFFFFFF
        result["status"] = status
        if status != 0:
            return result
        provider = trust.WTHelperProvDataFromStateData
        provider.argtypes, provider.restype = [w.HANDLE], c.c_void_p
        signer = trust.WTHelperGetProvSignerFromChain
        signer.argtypes, signer.restype = (
            [c.c_void_p, w.DWORD, w.BOOL, w.DWORD],
            c.c_void_p,
        )
        cert = trust.WTHelperGetProvCertFromChain
        cert.argtypes, cert.restype = (
            [c.c_void_p, w.DWORD],
            c.POINTER(ProviderCertificate),
        )
        source = provider(data.state)
        sign = signer(source, 0, False, 0) if source else None
        entry = cert(sign, 0) if sign else None
        if not entry or not entry.contents.certificate:
            result["status"] = -1
            return result
        context = entry.contents.certificate
        if not 0 < context.contents.size < 65536:
            result["status"] = -1
            return result
        raw = c.string_at(context.contents.data, context.contents.size)
        result["certificate_sha256"] = hashlib.sha256(raw).hexdigest()
        get_name = crypt.CertGetNameStringW
        get_name.argtypes = [
            c.POINTER(Certificate),
            w.DWORD,
            w.DWORD,
            c.c_void_p,
            w.LPWSTR,
            w.DWORD,
        ]
        get_name.restype = w.DWORD
        name = c.create_unicode_buffer(512)
        size = get_name(context, 4, 0, None, name, len(name))
        if 1 < size < len(name):
            result["publisher"] = name.value
        else:
            result["status"] = -1
        return result
    finally:
        data.state_action = 2  # WTD_STATEACTION_CLOSE, including failed checks.
        verify(None, c.byref(action), c.byref(data))
