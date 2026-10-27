"""Stable identity of the current Windows logon; never an unlock credential."""

import threading

import pywintypes
import win32api
import win32con
import win32security

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.windows_boot import boot_identity


def logon_identity(cancel: threading.Event | None = None) -> str:
    """Pair boot evidence with the token LUID, which may repeat after reboot."""
    try:
        token = win32security.OpenProcessToken(
            win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
        )
        try:
            statistics = win32security.GetTokenInformation(
                token, win32security.TokenStatistics
            )
            identifier = str(statistics["AuthenticationId"])
        finally:
            token.Close()
        return boot_identity(cancel or threading.Event()) + ":" + identifier
    except (OSError, pywintypes.error, OperationError) as exc:
        raise OperationError(Issue.LOGIN_STARTUP) from exc
