"""No-GUI trust helper; stdout uses the inherited pipe even in a windowed build."""

import ctypes
import json
from ctypes import wintypes
from pathlib import Path

from rclone_manager.infrastructure.windows_trust import verify_signature


def main(path: str) -> int:
    try:
        result = verify_signature(Path(path))
    except Exception:
        result = {"status": -1, "publisher": "", "certificate_sha256": ""}
    # PyInstaller --windowed sets sys.stdout=None; write exclusively to our
    # inherited Win32 stdout pipe, with no console or temporary result file.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle_api = kernel.GetStdHandle
    handle_api.argtypes, handle_api.restype = [wintypes.DWORD], wintypes.HANDLE
    write = kernel.WriteFile
    write.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    write.restype = wintypes.BOOL
    output = json.dumps(result).encode("utf-8")
    buffer = ctypes.create_string_buffer(output)
    count = wintypes.DWORD()
    success = write(
        handle_api(0xFFFFFFF5), buffer, len(output), ctypes.byref(count), None
    )
    return 0 if success and count.value == len(output) else 1


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1]))
