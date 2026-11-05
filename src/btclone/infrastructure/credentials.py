"""Lazy explicit Windows keyring backend shared by GUI and no-GUI helper."""

import time
from collections.abc import Callable
from typing import Protocol, cast

from btclone.domain.configuration import CredentialReference
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.credential_lock import credential_lease


class WindowsBackend(Protocol):
    persist: int

    def get_password(self, service: str, username: str | None) -> str | None: ...
    def set_password(self, service: str, username: str, password: str) -> None: ...
    def delete_password(self, service: str, username: str) -> None: ...


def backend() -> WindowsBackend:
    """Never invoke keyring discovery, user configuration or fallback backends."""
    try:
        from keyring.backends.Windows import WinVaultKeyring

        # The selected keyring backend has an untyped inherited constructor.
        # Keep its verified contract at this explicit, lazy adapter boundary.
        factory = cast(Callable[[], WindowsBackend], WinVaultKeyring)
        result = factory()
        result.persist = 2  # CRED_PERSIST_LOCAL_MACHINE: same user, this computer.
        if result.persist != 2:
            raise OperationError(Issue.CREDENTIAL)
        return result
    except Exception as exc:
        raise OperationError(Issue.CREDENTIAL) from exc


def validate_password(password: str) -> None:
    # Windows generic credential maximum is 2560 bytes; helper output is one line.
    try:
        encoded = password.encode("utf-16-le")
    except UnicodeError as exc:
        raise OperationError(Issue.CREDENTIAL) from exc
    if not password or any(c in password for c in "\x00\r\n") or len(encoded) > 2560:
        raise OperationError(Issue.CREDENTIAL)


class WindowsCredentialStore:
    """Immutable generations. No backend is imported until a secret is required."""

    def store(self, reference: CredentialReference, password: str) -> None:
        validate_password(password)
        try:
            with credential_lease():
                vault = backend()
                # None checks the exact service regardless of username, preventing
                # WinVaultKeyring's collision relocation of another existing entry.
                if vault.get_password(reference.service, None) is not None:
                    raise OperationError(Issue.CREDENTIAL)
                vault.set_password(reference.service, reference.username, password)
                # Independent writers can briefly make a new entry read as missing.
                # Confirm only this immutable write; never repeat the write or
                # accept a different value, and bound unavailable-store failures.
                deadline: float | None = None
                while (
                    observed := vault.get_password(
                        reference.service, reference.username
                    )
                ) != password:
                    if observed is not None:
                        raise OperationError(Issue.CREDENTIAL)
                    now = time.monotonic()
                    if deadline is None:
                        deadline = now + 1
                    if now >= deadline:
                        raise OperationError(Issue.CREDENTIAL)
                    time.sleep(0.02)
        except Exception as exc:
            raise OperationError(Issue.CREDENTIAL) from exc

    def retrieve(self, reference: CredentialReference) -> str:
        try:
            with credential_lease():
                password = backend().get_password(reference.service, reference.username)
                if password is None:
                    raise OperationError(Issue.CONFIG_LOCKED)
                validate_password(password)
                return password
        except OperationError:
            raise
        except Exception as exc:
            raise OperationError(Issue.CREDENTIAL) from exc

    def delete(self, reference: CredentialReference) -> None:
        try:
            with credential_lease():
                vault = backend()
                if (
                    vault.get_password(reference.service, reference.username)
                    is not None
                ):
                    vault.delete_password(reference.service, reference.username)
                if (
                    vault.get_password(reference.service, reference.username)
                    is not None
                ):
                    raise OperationError(Issue.CREDENTIAL)
        except Exception as exc:
            raise OperationError(Issue.CREDENTIAL) from exc
