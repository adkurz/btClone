"""No-GUI credential delivery exclusively to rclone's private stdout pipe."""

import ctypes as c
import json
import os
import sqlite3
import sys
from contextlib import closing
from ctypes import wintypes as w
from pathlib import Path

from btclone.domain.configuration import CredentialReference
from btclone.infrastructure.config_schema import (
    CONFIG_DATABASE_ID,
    CONFIG_DATABASE_VERSIONS,
)
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.paths import prepare_directory, verify_leaf


def main(arguments: list[str] | None = None) -> int:
    try:
        values = arguments if arguments is not None else sys.argv[1:]
        if len(values) != 6:
            return 1
        old_id, new_id, old, new, namespace, state_directory = values
        changing = os.environ.get("RCLONE_PASSWORD_CHANGE") == "1"
        config_id, generation = (new_id, new) if changing else (old_id, old)
        if generation == "none":
            # Initial encryption requests the new generation in change context.
            return 1
        reference = CredentialReference(config_id, generation, namespace)
        directory = Path(state_directory)
        if not directory.is_absolute() or not directory.is_dir():
            return 1
        prepare_directory(directory)
        database = directory / "configurations.sqlite3"
        verify_leaf(database)
        with closing(
            sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as connection:
            if (
                connection.execute("PRAGMA application_id").fetchone()[0]
                != CONFIG_DATABASE_ID
                or connection.execute("PRAGMA user_version").fetchone()[0]
                not in CONFIG_DATABASE_VERSIONS
            ):
                return 1
            row = connection.execute(
                "SELECT value FROM credentials WHERE service=?", (reference.service,)
            ).fetchone()
            if not row or CredentialReference(**json.loads(row[0])) != reference:
                return 1
        password = WindowsCredentialStore().retrieve(reference)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        get = kernel.GetStdHandle
        get.argtypes, get.restype = [w.DWORD], w.HANDLE
        handle = get(0xFFFFFFF5)
        kind = kernel.GetFileType
        kind.argtypes, kind.restype = [w.HANDLE], w.DWORD
        if kind(handle) != 3:  # FILE_TYPE_PIPE; never reveal to a console/file.
            return 1
        output = (password + "\n").encode("utf-8")
        write = kernel.WriteFile
        write.argtypes = [w.HANDLE, c.c_void_p, w.DWORD, c.POINTER(w.DWORD), c.c_void_p]
        write.restype = w.BOOL
        count = w.DWORD()
        buffer = c.create_string_buffer(output)
        return (
            0
            if write(handle, buffer, len(output), c.byref(count), None)
            and count.value == len(output)
            else 1
        )
    except Exception:
        # Neither traceback nor localized output can enter rclone's secret pipe.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
