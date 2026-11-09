"""Disposable native directory junctions, without file-symlink privileges."""

import struct
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest
import win32con
import win32file
import winioctlcon


def require_junction_traversal(path: Path) -> None:
    """Skip only positive traversal cases when the OS rejects their fixture."""
    try:
        path.stat()
    except OSError as exc:
        if exc.winerror != 448:
            raise
        pytest.skip("Windows blocks native junction traversal: error 448")


@contextmanager
def junction(link: Path, target: Path) -> Generator[Path]:
    """Own only the created link; never delete or traverse its target on cleanup."""
    link.mkdir()
    substitute = ("\\??\\" + str(target) + "\0").encode("utf-16-le")
    display = (str(target) + "\0").encode("utf-16-le")
    data = (
        struct.pack(
            "<LHHHHHH",
            0xA0000003,
            8 + len(substitute) + len(display),
            0,
            0,
            len(substitute) - 2,
            len(substitute),
            len(display) - 2,
        )
        + substitute
        + display
    )
    handle = win32file.CreateFile(
        str(link),
        win32con.GENERIC_WRITE,
        7,
        None,
        win32con.OPEN_EXISTING,
        win32con.FILE_FLAG_BACKUP_SEMANTICS | 0x00200000,
        None,
    )
    try:
        win32file.DeviceIoControl(
            handle, winioctlcon.FSCTL_SET_REPARSE_POINT, data, None
        )
    finally:
        handle.Close()
    try:
        assert link.is_junction()
        yield link
    finally:
        link.rmdir()
