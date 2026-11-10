"""A real nonrecursive directory probe against an isolated same-mode config."""

from dataclasses import replace
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from uuid import uuid4

from btclone.application.remote_operations import verified_operation
from btclone.application.remote_safety import secure_options
from btclone.application.remotes import RemoteService
from btclone.domain.config_work import WorkKind
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import ConnectionResult, ConnectionState, Remote
from btclone.infrastructure.config_files import (
    digest,
    observe,
    read,
    write_private,
)
from btclone.infrastructure.config_work import register, release
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.remote_connection import ConnectionFailure


@verified_operation
def test_connection(
    service: RemoteService, remote: Remote, path: str = ""
) -> ConnectionResult:
    """Empty listings succeed; unsupported listing is never called bad authentication.

    A test can refresh backend tokens in its disposable candidate, never overwrite
    the shared live configuration. Raw entries/errors are discarded in memory.
    """
    binding, definitions, _ = service.snapshot()
    service.selected(remote, binding)
    # Even an unsupported wrapper can cause rclone to contact other backends.
    # Establish the entire selected path before creating any listing controller.
    registry = service.registry(binding)
    providers = {provider.name: provider for provider in registry}
    for name in RemoteGraph.build(definitions, registry).lineage(remote.name):
        secure_options(providers[definitions[name]["type"]], definitions[name])
    if len(path) > 32768 or any(ord(c) < 32 for c in path):
        raise OperationError(Issue.REMOTE_INPUT)
    if any(
        "RCLONE_CONFIG_DIR" in value.upper()
        for definition in definitions.values()
        for value in definition.values()
    ):
        raise OperationError(Issue.REMOTE_CONTEXT)
    data = read(Path(binding.path))
    if digest(data) != binding.observation.sha256:
        raise OperationError(Issue.CONFIG_CONFLICT)
    root = service.repository.directory / "remote-tests"
    prepare_private_directory(root)
    if len(tuple(islice(root.iterdir(), 100))) >= 100:
        raise OperationError(Issue.WORK_FILES_FULL)
    directory = root / str(uuid4())
    prepare_private_directory(directory)
    candidate = directory / "test.conf"
    try:
        write_private(candidate, data)
        register(service.repository.directory, candidate, WorkKind.TEST)
        context = replace(binding, path=str(candidate), observation=observe(candidate))
        with service.controller(context).running() as rc:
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
    finally:
        try:
            if candidate.exists():
                dispose_leaf(candidate)
            dispose_leaf(directory, directory=True)
        finally:
            release(service.repository.directory, candidate)
    if observe(Path(binding.path)) != binding.observation:
        raise OperationError(Issue.CONFIG_CONFLICT)
    return ConnectionResult(remote, state, datetime.now(UTC).isoformat())
