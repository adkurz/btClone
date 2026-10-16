"""Non-mutating, bounded cache-handle checks before cooperative unmount."""

from pathlib import Path

import pywintypes
import win32api
import win32con
import win32file


def cache_open_files(root: Path) -> bool | None:
    """Return uncertainty on excessive/unreadable/reparse storage, never read data.

    Windows can defer VFS close after an application's close; an empty upload
    queue does not detect such a cache handle. A zero-sharing data-access handle
    detects open read/write/delete access without reading content or changing ACLs.
    Caller must still coordinate external writers; this is not a volume lock.
    """
    pending = [root]
    budget = 8192
    try:
        while pending:
            path = pending.pop()
            attributes = win32api.GetFileAttributes(str(path))
            if attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT:
                return None
            if attributes & win32con.FILE_ATTRIBUTE_DIRECTORY:
                for child in path.iterdir():
                    budget -= 1
                    if budget < 0:
                        return None
                    pending.append(child)
            else:
                try:
                    handle = win32file.CreateFile(
                        str(path),
                        win32con.GENERIC_READ,
                        0,
                        None,
                        win32con.OPEN_EXISTING,
                        0x00200000,
                        None,
                    )
                except pywintypes.error as exc:
                    if exc.winerror in {32, 33}:
                        return True
                    if exc.winerror != 2:
                        return None
                else:
                    handle.Close()
        return False
    except OSError, pywintypes.error:
        return None
