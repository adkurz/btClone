"""A real nonrecursive directory probe against the live configuration."""

from datetime import UTC, datetime

from btclone.application.remote_operations import verified_operation
from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import ConnectionResult, ConnectionState, Remote
from btclone.infrastructure.remote_connection import ConnectionFailure


@verified_operation
def test_connection(
    service: RemoteService, remote: Remote, path: str = ""
) -> ConnectionResult:
    """List one directory using rclone and the selected live configuration."""
    binding, definitions, remotes = service.snapshot()
    service.selected(remote, binding)
    remote = next(row for row in remotes if row.remote_id == remote.remote_id)
    if len(path) > 32768 or any(ord(c) < 32 for c in path):
        raise OperationError(Issue.REMOTE_INPUT)
    # A listing can execute backend commands or send credentials through a wrapper.
    registry = service.registry(binding)
    providers = {provider.name: provider for provider in registry}
    for name in RemoteGraph.build(definitions, registry, root=remote.name).lineage(
        remote.name
    ):
        secure_options(
            providers[definitions[name]["type"]],
            definitions[name],
            allow_external_ssh=True,
        )
    try:
        with service.controller(binding).running() as rc:
            result = rc.call(
                "operations/list",
                {
                    "fs": remote.name + ":" + path,
                    "remote": "",
                    "opt": {"dirsOnly": True, "recurse": False},
                    "_config": {
                        "Timeout": "8s",
                        "ConnectTimeout": "3s",
                        "Retries": 1,
                        "LowLevelRetries": 1,
                    },
                },
            )
            if not isinstance(result.get("list"), list):
                raise OperationError(Issue.RC)
        state = ConnectionState.SUCCESS
    except ConnectionFailure as exc:
        state = exc.state
    except OperationError as exc:
        if exc.issue not in {Issue.RC, Issue.TIMEOUT}:
            raise
        state = ConnectionState.NETWORK
    return ConnectionResult(remote, state, datetime.now(UTC).isoformat())
