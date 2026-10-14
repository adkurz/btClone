"""A real nonrecursive directory probe against an isolated same-mode config."""

from dataclasses import replace
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from uuid import uuid4

from rclone_manager.application.remote_safety import secure_options
from rclone_manager.application.remotes import RemoteService
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remote_graph import SINGLE_TARGET, RemoteGraph
from rclone_manager.domain.remotes import ConnectionResult, ConnectionState, Remote
from rclone_manager.infrastructure.config_files import (
    digest,
    observe,
    read,
    write_private,
)
from rclone_manager.infrastructure.owned_files import dispose_leaf
from rclone_manager.infrastructure.paths import prepare_directory
from rclone_manager.infrastructure.remote_connection import ConnectionFailure


def test_connection(
    service: RemoteService, remote: Remote, path: str = ""
) -> ConnectionResult:
    """Empty listings succeed; unsupported listing is never called bad authentication.

    A test can refresh backend tokens in its disposable candidate, never overwrite
    the shared live configuration. Raw entries/errors are discarded in memory.
    """
    binding, definitions, _ = service.snapshot()
    service.selected(remote, binding)
    provider = service.provider(binding, remote.backend)
    fields = definitions[remote.name]
    if remote.backend in SINGLE_TARGET:
        registry = service.registry(binding)
        for name in RemoteGraph.build(definitions, registry).lineage(remote.name):
            nested = next(p for p in registry if p.name == definitions[name]["type"])
            secure_options(nested, definitions[name], connection=True)
    else:
        secure_options(provider, fields, connection=True)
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
    prepare_directory(root)
    if len(tuple(islice(root.iterdir(), 100))) >= 100:
        raise OperationError(Issue.CLEANUP)
    directory = root / str(uuid4())
    prepare_directory(directory)
    candidate = directory / "test.conf"
    try:
        write_private(candidate, data)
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
        if candidate.exists():
            dispose_leaf(candidate)
        dispose_leaf(directory, directory=True)
    if observe(Path(binding.path)) != binding.observation:
        raise OperationError(Issue.CONFIG_CONFLICT)
    return ConnectionResult(remote, state, datetime.now(UTC).isoformat())
