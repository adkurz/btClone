"""Same-user config-identity exclusion, independent of the settings directory."""

from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID

import pywintypes
import win32event
import win32security

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import private_descriptor, user_sid


@contextmanager
def config_lease(config_id: str) -> Generator[None]:
    """Never wait indefinitely or treat a process lock as external-writer control."""
    if str(UUID(config_id)) != config_id:
        raise OperationError(Issue.CONFIG_INVALID)
    attributes = win32security.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = private_descriptor()
    handle = None
    owned = False
    try:
        handle = win32event.CreateMutex(
            attributes,
            False,
            f"Local\\btClone-config-{user_sid()}-{config_id}",
        )
        result = win32event.WaitForSingleObject(handle, 0)
        if result not in {win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED}:
            raise OperationError(Issue.CONFIG_CONFLICT)
        owned = True
        yield
    except pywintypes.error as exc:
        raise OperationError(Issue.CONFIG_ACCESS) from exc
    finally:
        if handle:
            if owned:
                win32event.ReleaseMutex(handle)
            handle.Close()
