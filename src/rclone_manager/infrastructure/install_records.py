"""Bounded read-only discovery of known Windows rclone installation records."""

import threading
import time
import winreg


def rclone_locations(cancel: threading.Event) -> tuple[str, ...]:
    """Uninstall metadata is a discovery hint, never executable trust evidence.

    App-assisted installations will add their own explicit records in Phase 2.
    Here, accept only rclone's named entry and a string InstallLocation; every
    resulting executable still goes through the real PE/version/identity probe.
    """
    locations: dict[str, str] = {}
    deadline = time.monotonic() + 2.0
    key_name = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, key_name, 0, winreg.KEY_READ | view) as root:
                    count = min(winreg.QueryInfoKey(root)[0], 2048)
                    for index in range(count):
                        if cancel.is_set() or time.monotonic() >= deadline:
                            return tuple(locations.values())
                        try:
                            name = winreg.EnumKey(root, index)
                            with winreg.OpenKey(root, name) as entry:
                                display, _ = winreg.QueryValueEx(entry, "DisplayName")
                                if (
                                    not isinstance(display, str)
                                    or display.casefold() != "rclone"
                                ):
                                    continue
                                value, kind = winreg.QueryValueEx(
                                    entry, "InstallLocation"
                                )
                                if kind == winreg.REG_SZ and isinstance(value, str):
                                    locations[value.casefold()] = value
                        except OSError:
                            # Optional records may disappear during package updates.
                            continue
            except OSError:
                # A record hint is optional; PATH and explicit browsing still work.
                continue
    return tuple(locations.values())
