"""Exclude a data purge from application startup across this user's sessions."""

from collections.abc import Generator
from contextlib import contextmanager

import pywintypes
import win32api
import win32con
import win32event
import win32security
import winerror

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import private_descriptor, user_sid


@contextmanager
def user_data_access(*, removing: bool = False) -> Generator[None]:
    """Advertise presence before checking the opposing operation's marker."""
    root = f"Global\\btClone-user-data-{user_sid()}"
    active, purge = root + "-active", root + "-purge"
    own, opposing = (purge, active) if removing else (active, purge)
    issue = Issue.CLEANUP if removing else Issue.STATE_STORAGE
    attributes = win32security.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = private_descriptor()
    handle = win32event.CreateMutex(attributes, False, own)
    try:
        if removing and win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            raise OperationError(issue)
        try:
            other = win32event.OpenMutex(win32con.SYNCHRONIZE, False, opposing)
        except pywintypes.error as exc:
            if exc.winerror != winerror.ERROR_FILE_NOT_FOUND:
                raise OperationError(issue) from exc
        else:
            other.Close()
            raise OperationError(issue)
        yield
    finally:
        handle.Close()
