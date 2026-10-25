"""Same-source transfer readback accepts equivalent settings, never new authority."""

from dataclasses import replace
from pathlib import Path

from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import ConfigSourceMode, LaunchContext
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_environment import location_context
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_lock import config_lease


def refresh(
    service: ConfigBindingService,
    expected: LaunchContext,
    evidence: LiveConfiguration,
) -> None:
    """Allow file replacement/token renewal only under the original source and grant.

    Evidence is a session-only keyed MAC of every source/destination/backup
    dependency. Unknown token fields, refresh grants, options and crypt keys stay
    pinned. Independent writers remain outside the application's configuration
    lease; both readback and the subsequent preflight reject another revision.
    """
    original = expected.binding
    with config_lease(original.config_id):
        service.require_idle()
        before = service.repository.active()
        if (
            before is None
            or replace(before, observation=original.observation) != original
            or service.context(before) != replace(expected, binding=before)
            or (
                original.location_context
                and location_context(original.source) != original.location_context
            )
            or (
                original.source == ConfigSourceMode.RCLONE_DEFAULT
                and str(service.discover(Path(original.cwd))).casefold()
                != original.path.casefold()
            )
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
        current = observe(Path(original.path))
        if (
            replace(
                current,
                sha256=original.observation.sha256,
                identity=original.observation.identity,
            )
            != original.observation
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
        if current == original.observation:
            return  # The ordinary preflight still reads and validates this revision.
        binding = replace(before, observation=current)
        definitions = service.definitions(binding)
        evidence.require_compatible(definitions)
        if observe(Path(original.path)) != current:
            raise OperationError(Issue.CONFIG_CONFLICT)
        service.repository.save(binding, before)
