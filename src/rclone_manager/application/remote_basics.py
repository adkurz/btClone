"""Safe basic remote CRUD; changes are validated before the shared commit."""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from rclone_manager.application.remote_safety import independent
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import Remote, RemoteResult, remote_name
from rclone_manager.infrastructure.config_files import observe
from rclone_manager.infrastructure.config_lock import config_lease

if TYPE_CHECKING:
    from rclone_manager.application.remotes import RemoteService


def basic(
    service: RemoteService, action: str, remote: Remote, name: str = ""
) -> RemoteResult:
    active = service.service.verified_active()
    with config_lease(active.config_id):
        binding, definitions, remotes = service.snapshot()
        service.selected(remote, binding)
        if action not in {"duplicate", "rename", "delete"}:
            raise OperationError(Issue.REMOTE_INPUT)
        registry = service.registry(binding)
        independent(remote.name, definitions, registry)
        if action != "delete":
            remote_name(name)
            if name in {r.name for r in remotes}:
                raise OperationError(Issue.REMOTE_INPUT)
        service.transactions.backup(binding)
        pending, before = service.transactions.commit.prepare(
            binding,
            Path(binding.path),
            binding.observation.protection,
            None,
            "replace",
        )
        candidate = replace(
            pending.after,
            path=pending.candidate,
            observation=observe(Path(pending.candidate)),
        )
        with service.controller(candidate).running() as rc:
            expected = dict(before)
            if action != "delete":
                fields = dict(before[remote.name])
                fields.pop("type")
                result = rc.call(
                    "config/create",
                    {
                        "name": name,
                        "type": remote.backend,
                        "parameters": fields,
                        "opt": {"nonInteractive": True, "noObscure": True},
                    },
                )
                if result.get("State") or result.get("Error"):
                    raise OperationError(Issue.REMOTE_UNSUPPORTED)
                expected[name] = before[remote.name]
            if action != "duplicate":
                rc.call("config/delete", {"name": remote.name})
                expected.pop(remote.name)
            if rc.definitions() != expected:
                raise OperationError(Issue.CONFIG_INVALID)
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
