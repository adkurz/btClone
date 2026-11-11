"""Review local WebDAV token commands before an operation can run them."""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from btclone.application.remote_operations import verified_operation
from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Remote
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_lock import config_lease

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService


@dataclass(frozen=True)
class WebdavCommandOffer:
    remote: Remote
    path: str
    cwd: str
    target: str
    command: str = field(repr=False)
    trusted: bool


def _digest(binding: ConfigBinding, command: str) -> str:
    context = (binding.path, binding.observation.target, binding.cwd, command)
    return hashlib.sha256(json.dumps(context).encode()).hexdigest()


def _command(fields: dict[str, str]) -> str:
    return (
        fields.get("bearer_token_command", "") if fields.get("type") == "webdav" else ""
    )


def require_command_trust(
    service: RemoteService,
    binding: ConfigBinding,
    remotes: tuple[Remote, ...],
    name: str,
    fields: dict[str, str],
) -> bool:
    """Require trust for the actual WebDAV remote, including through wrappers."""
    command = _command(fields)
    if not command:
        return False
    remote = next((remote for remote in remotes if remote.name == name), None)
    if remote is None or not service.identities.command_trusted(
        remote, _digest(binding, command)
    ):
        raise OperationError(Issue.WEBDAV_COMMAND_TRUST)
    return True


def _inspect(
    service: RemoteService, remote: Remote
) -> tuple[ConfigBinding, WebdavCommandOffer]:
    binding, definitions, _ = service.snapshot()
    service.selected(remote, binding)
    command = _command(definitions[remote.name])
    return binding, WebdavCommandOffer(
        remote,
        binding.path,
        binding.cwd,
        binding.observation.target,
        command,
        bool(
            command
            and service.identities.command_trusted(remote, _digest(binding, command))
        ),
    )


@verified_operation
def inspect_command(service: RemoteService, remote: Remote) -> WebdavCommandOffer:
    """Read the command without instantiating any backend."""
    return _inspect(service, remote)[1]


@verified_operation
def set_command_trust(
    service: RemoteService, offer: WebdavCommandOffer, *, allow: bool
) -> None:
    """Save only a fingerprint after checking the reviewed source and command again."""
    with config_lease(offer.remote.config_id):
        binding, current = _inspect(service, offer.remote)
        if not current.command or current != offer:
            raise OperationError(Issue.REMOTE_STALE)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        service.identities.set_command_trust(
            offer.remote, _digest(binding, offer.command), allow=allow
        )
