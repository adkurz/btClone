"""Publish a reviewed remote using the latest compatible source revision."""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from btclone.application.config_cleanup import cleanup_committed, discard_draft_on_error
from btclone.application.config_source_snapshot import source_snapshot
from btclone.application.remote_operations import apply_definition
from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import RemoteResult
from btclone.infrastructure.config_files import observe

if TYPE_CHECKING:
    from btclone.application.remote_setup_state import Setup
    from btclone.application.remotes import RemoteService


def publish_setup(
    service: RemoteService,
    setup: Setup,
    candidate: ConfigBinding,
    approved: dict[str, dict[str, str]],
) -> RemoteResult:
    """Reuse an unchanged source or apply only the reviewed entry to fresh bytes."""
    original = setup.launch.binding
    creating = setup.name not in setup.before
    affected = () if creating else (setup.name,)
    service.service.guards.require_remote_write(original.config_id, affected)
    service.service.require_idle()
    stored = service.repository.active()
    if (
        stored is None
        or stored.path != original.path
        or stored.observation.protection != original.observation.protection
        or service.service.context(replace(stored, observation=original.observation))
        != setup.launch
    ):
        raise OperationError(Issue.CONFIG_CONFLICT)
    binding = service.service.observe_binding(original, fresh_revision=True)
    if binding == original == stored:
        return service.publish(
            setup.pending,
            candidate,
            approved,
            setup.identities,
            cancellable=True,
            affected=affected,
        )
    with source_snapshot(service.service, stored, fresh_revision=True) as source:
        if source.context.binding != binding:
            raise OperationError(Issue.CONFIG_CONFLICT)
        current = source.definitions()
        expected = {**current, setup.name: approved[setup.name]}
        _require_compatible(service, setup, approved, current, expected)
        rows = service.identities.refresh(
            binding.config_id, binding.observation.sha256, current, persist=False
        )
        identity = next(row for row in setup.identities if row[1] == setup.name)
        identities = tuple((row.remote_id, row.name, row.backend) for row in rows)
        if not creating and identity not in identities:
            raise OperationError(Issue.REMOTE_STALE)
        if creating:
            identities += (identity,)

        if binding == original:
            source.adopt_revision()
            return service.publish(
                setup.pending,
                candidate,
                approved,
                identities,
                cancellable=True,
                affected=affected,
            )
        pending, _ = service.transactions.commit.prepare_remote(source)
        with discard_draft_on_error(
            lambda: service.transactions.commit.discard_remote(pending)
        ):
            path = Path(pending.candidate)
            updated = replace(binding, path=str(path), observation=observe(path))
            with service.controller(updated).running() as rc:
                apply_definition(
                    rc, setup.name, current.get(setup.name), approved[setup.name]
                )
            updated = replace(updated, observation=observe(path))
            if service.service.definitions(updated) != expected:
                raise OperationError(Issue.CONFIG_CONFLICT)
            source.adopt_revision()
            result = service.publish(
                pending,
                updated,
                expected,
                identities,
                cancellable=True,
                affected=affected,
            )
    failed = cleanup_committed(
        service.repository.directory,
        Path(candidate.path),
        expected_sha256=candidate.observation.sha256,
        remove_directory=True,
    )
    if failed and result.config_view is not None:
        return replace(
            result, config_view=replace(result.config_view, cleanup_failed=True)
        )
    return result


def _require_compatible(
    service: RemoteService,
    setup: Setup,
    approved: dict[str, dict[str, str]],
    current: dict[str, dict[str, str]],
    expected: dict[str, dict[str, str]],
) -> None:
    """Protect the selected definition and the reviewed downstream settings."""
    name = setup.name
    if current.get(name) != setup.before.get(name):
        raise OperationError(Issue.CONFIG_CONFLICT)
    if current == setup.before:
        return
    registry = service.registry(setup.launch.binding)
    lineage = RemoteGraph.build(approved, registry, root=name).lineage(name)
    if lineage != RemoteGraph.build(expected, registry, root=name).lineage(name) or any(
        approved[dependency] != expected[dependency] for dependency in lineage[1:]
    ):
        raise OperationError(Issue.CONFIG_CONFLICT)
