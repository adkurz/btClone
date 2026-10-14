"""Crypt setup constraints distinct from configuration-file protection."""

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remote_graph import RemoteGraph, target
from rclone_manager.domain.remotes import Provider

RISK_FIELDS = frozenset(
    {
        "remote",
        "password",
        "password2",
        "filename_encryption",
        "directory_name_encryption",
        "filename_encoding",
        "suffix",
    }
)


def validate_crypt(
    name: str,
    effective: dict[str, str],
    definitions: dict[str, dict[str, str]],
    providers: tuple[Provider, ...],
    changed: set[str],
    acknowledged: bool,
) -> None:
    """Creation/key/path changes require explicit loss-of-access acknowledgement.

    A crypt target is an existing named backend. This deliberately rules out
    inline definitions and cycles rather than attempting to interpret secrets.
    The UI warns about nonempty targets even when remote listing is unavailable.
    """
    if (name not in definitions or changed & RISK_FIELDS) and not acknowledged:
        raise OperationError(Issue.REMOTE_CRYPT_CONFIRM)
    if not effective.get("password"):
        raise OperationError(Issue.REMOTE_INPUT)
    if effective.get("filename_encryption", "standard") not in {
        "standard",
        "obfuscate",
        "off",
    } or effective.get("filename_encoding", "base32") not in {
        "base32",
        "base64",
        "base32768",
    }:
        raise OperationError(Issue.REMOTE_INPUT)
    if target(effective.get("remote", ""), set(definitions)) is None and (
        name not in definitions
        or effective.get("remote") != definitions[name].get("remote")
    ):
        raise OperationError(Issue.REMOTE_DEPENDENCY)
    expected = {**definitions, name: {**effective, "type": "crypt"}}
    RemoteGraph.build(expected, providers).require_safe()
