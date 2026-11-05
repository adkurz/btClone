"""Coordinate this user's vault operations across helpers and app processes."""

from collections.abc import Generator
from contextlib import contextmanager

import pywintypes
import win32event
import win32security

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import private_descriptor, user_sid


@contextmanager
def credential_lease() -> Generator[None]:
    """Keep a vault mutation and confirmation together, with a five-second wait.

    Distinct credential namespaces still share the same Windows vault. Helpers
    and other btClone processes use this same-user, cross-session mutex; other
    applications remain independent writers. Plaintext paths never acquire it.
    """
    attributes = win32security.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = private_descriptor()
    handle = None
    owned = False
    try:
        handle = win32event.CreateMutex(
            attributes, False, f"Global\\btClone-vault-{user_sid()}"
        )
        result = win32event.WaitForSingleObject(handle, 5000)
        if result not in {win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED}:
            raise OperationError(Issue.CREDENTIAL)
        owned = True
        yield
    except pywintypes.error as exc:
        raise OperationError(Issue.CREDENTIAL) from exc
    finally:
        if handle:
            try:
                if owned:
                    win32event.ReleaseMutex(handle)
            finally:
                handle.Close()
