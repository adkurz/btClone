"""A real nonrecursive directory probe against the live configuration."""

from datetime import UTC, datetime

from btclone.application.remote_operations import verified_operation
from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneResponseError
from btclone.domain.remote_directory import MAX_REMOTE_PATH
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import (
    ConnectionResult,
    ConnectionStage,
    ConnectionState,
    Remote,
)
from btclone.infrastructure.remote_connection import ConnectionFailure


def check_listing(
    service: RemoteService,
    binding: ConfigBinding,
    definitions: dict[str, dict[str, str]],
    remote: Remote,
) -> tuple[str, ...]:
    """Return the checked chain, including wrappers that can forward credentials."""
    registry = service.registry(binding)
    providers = {provider.name: provider for provider in registry}
    lineage = RemoteGraph.build(definitions, registry, root=remote.name).lineage(
        remote.name
    )
    for name in lineage:
        secure_options(
            providers[definitions[name]["type"]],
            definitions[name],
            allow_external_ssh=True,
        )
    return lineage


def directory_request(remote: Remote, path: str) -> dict[str, object]:
    """Keep probes and browsing on the same single-level listing policy."""
    return {
        "fs": remote.name + ":" + path,
        "remote": "",
        "opt": {"dirsOnly": True, "recurse": False},
        "_config": {
            "Timeout": "8s",
            "ConnectTimeout": "3s",
            "Retries": 1,
            "LowLevelRetries": 1,
        },
    }


@verified_operation
def test_connection(
    service: RemoteService, remote: Remote, path: str = ""
) -> ConnectionResult:
    """List one directory using rclone and the selected live configuration."""
    selected = service.service.executable
    version = selected.version if selected is not None else ""
    stage = ConnectionStage.READ_CONFIGURATION
    provider_status = control_status = None
    cause = None
    rclone_message = ""
    try:
        binding, definitions, remotes = service.snapshot()
        service.selected(remote, binding)
        remote = next(row for row in remotes if row.remote_id == remote.remote_id)
        if len(path) > MAX_REMOTE_PATH or any(ord(c) < 32 for c in path):
            raise OperationError(Issue.REMOTE_INPUT)

        stage = ConnectionStage.READ_BACKENDS
        check_listing(service, binding, definitions, remote)

        stage = ConnectionStage.START_CONTROL
        with service.controller(binding).running() as rc:
            stage = ConnectionStage.LIST_DIRECTORY
            result = rc.call("operations/list", directory_request(remote, path))
            if not isinstance(result.get("list"), list):
                raise OperationError(Issue.RC)
        state = ConnectionState.SUCCESS
    except ConnectionFailure as exc:
        state = exc.state
        provider_status = exc.provider_status
        control_status = exc.control_status
        cause = exc.cause
        rclone_message = exc.rclone_message
    except OperationError as exc:
        if exc.issue not in {Issue.RC, Issue.TIMEOUT}:
            raise
        if isinstance(exc, RcloneResponseError):
            rclone_message = exc.rclone_message
        state = (
            ConnectionState.LOCAL_CONTROL_TIMEOUT
            if exc.issue == Issue.TIMEOUT
            else ConnectionState.LOCAL_CONTROL
        )
    return ConnectionResult(
        remote,
        state,
        datetime.now(UTC).isoformat(),
        stage,
        version,
        provider_status,
        control_status,
        cause,
        rclone_message,
    )
