"""Load settings and isolate passwords for native protected editing."""

import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import SINGLE_TARGET, target
from btclone.domain.remotes import Provider, Remote, RemoteEditor
from btclone.infrastructure.remote_password import password_value

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService


def visible_value(value: str) -> bool:
    """Show ordinary endpoints, but preserve ambiguous/credential-bearing URIs.

    No backend or option-name allowlist is needed. Userinfo, queries and
    fragments may contain credentials; never sanitize a stored value because
    displaying a partial value could later overwrite the complete original.
    """
    # Only scan the start of each potential scheme once, even on long roots.
    matches = re.finditer(
        r"(?<![a-z0-9+.-])[0-9+.-]*([a-z][a-z0-9+.-]*://)", value, re.I
    )
    match = next(matches, None)
    if not match:
        return True
    if match.start(1) or next(matches, None) or any(c.isspace() for c in value):
        return False
    try:
        parts = urlsplit(value)
        return bool(parts.hostname) and not (
            parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
        )
    except ValueError:
        return False


def editor(service: RemoteService, remote: Remote, diagnostics: bool) -> RemoteEditor:
    binding, definitions, remotes = service.snapshot()
    service.selected(remote, binding, read_only=diagnostics)
    remote = next(row for row in remotes if row.remote_id == remote.remote_id)
    fields = definitions[remote.name]
    try:
        provider = service.provider(binding, remote.backend)
    except OperationError as error:
        if not diagnostics or error.issue != Issue.REMOTE_METADATA:
            raise
        # The details still identify a remote whose schema cannot be loaded.
        provider = Provider(remote.backend, "", ())
    # Unknown options and secrets stay in the original file. Sensitive alone
    # is not a secret-input flag in rclone's metadata.
    values = {
        o.name: fields[o.name]
        for o in provider.options
        if o.name in fields
        and not any(p.secret for p in provider.options if p.name == o.name)
        and visible_value(fields[o.name])
    }
    if provider.name in SINGLE_TARGET and "remote" in values:
        try:
            target(values["remote"], set(definitions))
        except OperationError:
            # Inline backend expressions can contain passwords/API keys.
            values.pop("remote")
    if diagnostics:
        visible_names = {o.name for o in provider.options if not o.hidden}
        return RemoteEditor(
            remote,
            provider,
            {name: value for name, value in values.items() if name in visible_names},
            frozenset(fields),
        )
    passwords = {
        o.name: password_value(fields[o.name])
        for o in provider.options
        if o.password and o.name in fields
    }
    return RemoteEditor(
        remote,
        provider,
        values,
        frozenset(fields),
        targets=remotes,
        passwords=passwords,
    )
