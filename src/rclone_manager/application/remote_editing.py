"""Redacted remote editor models; no inline credentials cross to native UI."""

import re
from typing import TYPE_CHECKING

from rclone_manager.domain.models import OperationError
from rclone_manager.domain.remote_graph import SINGLE_TARGET, target
from rclone_manager.domain.remotes import Provider, Remote, RemoteEditor

if TYPE_CHECKING:
    from rclone_manager.application.remotes import RemoteService


def editor(service: RemoteService, remote: Remote, diagnostics: bool) -> RemoteEditor:
    binding, definitions, remotes = service.snapshot()
    service.selected(remote, binding, read_only=diagnostics)
    fields = definitions[remote.name]
    if diagnostics:
        return RemoteEditor(
            remote, Provider(remote.backend, "", ()), {}, frozenset(fields)
        )
    provider = service.provider(binding, remote.backend)
    # Unknown/sensitive options and URI credentials remain in the original file.
    values = {
        o.name: fields[o.name]
        for o in provider.options
        if o.name in fields
        and not any(p.secret for p in provider.options if p.name == o.name)
        and not re.search(r"[a-z][a-z0-9+.-]*://", fields[o.name], re.I)
    }
    if provider.name in SINGLE_TARGET and "remote" in values:
        try:
            target(values["remote"], set(definitions))
        except OperationError:
            # Inline backend expressions can contain passwords/API keys.
            values.pop("remote")
    return RemoteEditor(remote, provider, values, frozenset(fields), targets=remotes)
