"""Safe basic remote CRUD; changes are validated before the shared commit."""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from btclone.application.config_source_snapshot import source_snapshot
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import Remote, RemoteResult, remote_name
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_lock import config_lease

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService
    from btclone.infrastructure.config_rc import ConfigController


def basic(
    service: RemoteService, action: str, remote: Remote, name: str = ""
) -> RemoteResult:
    active = service.service.verified_active()
    service.service.require_quiescent()
    if action == "delete" and service.service.remote_referenced(
        remote.config_id, remote.remote_id
    ):
        raise OperationError(Issue.MOUNT_BUSY)
    with (
        config_lease(active.config_id),
        source_snapshot(service.service, active) as source,
    ):
        binding = source.context.binding
        definitions = source.definitions()
        remotes = service.identities.refresh(
            binding.config_id, binding.observation.sha256, definitions
        )
        service.selected(remote, binding)
        if action not in {"duplicate", "rename", "delete"}:
            raise OperationError(Issue.REMOTE_INPUT)
        registry = service.registry(binding)
        graph = RemoteGraph.build(definitions, registry)
        graph.require_safe()
        if action == "rename":
            affected = {remote.name, *graph.dependents(remote.name)}
            if any(
                service.service.remote_recovering(r.config_id, r.remote_id)
                for r in remotes
                if r.name in affected
            ):
                raise OperationError(Issue.MOUNT_IDENTITY)
        if action == "delete" and graph.dependents(remote.name):
            raise OperationError(Issue.REMOTE_DEPENDENCY)
        if action != "delete":
            remote_name(name)
            if name in {r.name for r in remotes}:
                raise OperationError(Issue.REMOTE_INPUT)
        pending, before = service.transactions.commit.prepare_remote(source)
        try:
            candidate = replace(
                pending.after,
                path=pending.candidate,
                observation=observe(Path(pending.candidate)),
            )
            with service.controller(candidate).running() as rc:
                expected = _mutate_candidate(rc, graph, before, action, remote, name)
            updates = [
                (
                    r.remote_id,
                    name if action == "rename" and r == remote else r.name,
                    r.backend,
                )
                for r in remotes
                if action != "delete" or r != remote
            ]
            if action == "duplicate":
                updates.append((str(uuid4()), name, remote.backend))
            return service.publish(
                pending,
                replace(candidate, observation=observe(Path(pending.candidate))),
                expected,
                tuple(updates),
            )
        except Exception:
            service.transactions.commit.discard_remote(pending)
            raise


def _mutate_candidate(
    rc: ConfigController,
    graph: RemoteGraph,
    before: dict[str, dict[str, str]],
    action: str,
    remote: Remote,
    name: str,
) -> dict[str, dict[str, str]]:
    """Apply CRUD only to the private candidate; compare every field before publish."""
    expected = dict(before)
    if action != "delete":
        fields = dict(before[remote.name])
        fields.pop("type")
        parameters = dict(fields)
        if fields.get("token"):
            # Rclone's ephemeral choice preserves the stored token;
            # cloning/renaming does not authorize a new browser login.
            parameters["config_refresh_token"] = "false"
        result = rc.call(
            "config/create",
            {
                "name": name,
                "type": remote.backend,
                "parameters": parameters,
                "opt": {"nonInteractive": True, "noObscure": True},
            },
        )
        if result.get("State") or result.get("Error"):
            raise OperationError(Issue.REMOTE_UNSUPPORTED)
        expected[name] = before[remote.name]
    if action == "rename":
        expected = graph.renamed(before, remote.name, name)
        for dependent, fields in expected.items():
            if dependent != name and fields != before[dependent]:
                result = rc.call(
                    "config/update",
                    {
                        "name": dependent,
                        "parameters": {"remote": fields["remote"]},
                        "opt": {"nonInteractive": True, "noObscure": True},
                    },
                )
                if result.get("State") or result.get("Error"):
                    raise OperationError(Issue.REMOTE_UNSUPPORTED)
    if action != "duplicate":
        rc.call("config/delete", {"name": remote.name})
        expected.pop(remote.name, None)
    if rc.definitions() != expected:
        raise OperationError(Issue.CONFIG_INVALID)
    return expected
