"""Bounded JSON output to the inherited pipe, including windowed executables."""

import ctypes as c
import json
from ctypes import wintypes as w


def write_result(result: dict[str, object]) -> int:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    get = kernel.GetStdHandle
    get.argtypes, get.restype = [w.DWORD], w.HANDLE
    write = kernel.WriteFile
    write.argtypes = [w.HANDLE, c.c_void_p, w.DWORD, c.POINTER(w.DWORD), c.c_void_p]
    write.restype = w.BOOL
    output = json.dumps(result).encode("utf-8")
    if len(output) > 2048:
        return 1
    buffer = c.create_string_buffer(output)
    count = w.DWORD()
    success = write(get(0xFFFFFFF5), buffer, len(output), c.byref(count), None)
    return 0 if success and count.value == len(output) else 1
