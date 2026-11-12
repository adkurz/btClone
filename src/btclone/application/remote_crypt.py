"""Crypt setup constraints distinct from configuration-file protection."""

from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph, target
from btclone.domain.remotes import Provider

RISK_FIELDS = frozenset(
    {
        "remote",
        "password",
        "password2",
        "filename_encryption",
        "directory_name_encryption",
        "filename_encoding",
        "suffix",
        "no_data_encryption",
        "pass_bad_blocks",
    }
)


def require_crypt_consent(
    changed: set[str], acknowledged: bool, *, creating: bool = False
) -> None:
    """Confirm risky changes without interpreting or forbidding backend values."""
    if (creating or changed & RISK_FIELDS) and not acknowledged:
        raise OperationError(Issue.REMOTE_CRYPT_CONFIRM)


def validate_crypt(
    name: str,
    effective: dict[str, str],
    definitions: dict[str, dict[str, str]],
    providers: tuple[Provider, ...],
    changed: set[str],
    acknowledged: bool,
) -> None:
    """Check consent and manager-owned dependency safety, not backend semantics.

    A crypt target is an existing named backend. This deliberately rules out
    inline definitions and cycles rather than attempting to interpret secrets.
    The UI explains content/integrity and loss-of-access risks before setup,
    including nonempty targets when remote listing is unavailable.
    """
    require_crypt_consent(changed, acknowledged, creating=name not in definitions)
    if target(effective.get("remote", ""), set(definitions)) is None and (
        name not in definitions
        or effective.get("remote") != definitions[name].get("remote")
    ):
        raise OperationError(Issue.REMOTE_DEPENDENCY)
    expected = {**definitions, name: {**effective, "type": "crypt"}}
    RemoteGraph.build(expected, providers, root=name).lineage(name)
