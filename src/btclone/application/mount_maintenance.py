"""Executable revalidation and consent-driven writer quiescence on the worker."""

from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError, State
from btclone.domain.mounts import MountObservation, MountState
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.executable_lease import executable_lease
from btclone.infrastructure.process import run_probe

if TYPE_CHECKING:
    from btclone.application.mounts import MountService


def revalidate_executable(service: MountService) -> None:
    """Validate in place. Provider caches key on the new executable hash/context."""
    configurations = service.configurations
    previous = configurations.executable
    if previous is None:
        raise OperationError(Issue.MISSING)
    selected = WindowsDependencies(service.cancel).rclone(previous.path)
    if selected.state != State.READY:
        raise OperationError(selected.issue)
    with executable_lease(Path(selected.path), selected.sha256, service.cancel):
        output = run_probe(
            Path(selected.path),
            ("mount", "--help"),
            service.cancel,
            output_limit=131072,
        )
        rc = run_probe(Path(selected.path), ("help", "flags", "rc"), service.cancel)
        if b"--rc-htpasswd" not in rc or any(
            flag not in output for flag in (b"--vfs-cache-mode", b"--network-mode")
        ):
            raise OperationError(Issue.VERSION)
    if (previous.path, previous.sha256, previous.identity) != (
        selected.path,
        selected.sha256,
        selected.identity,
    ):
        configurations.executable = selected
        configurations.protection_available = False
        view = configurations.reload()
        service.publish_configuration(view)
        if view.state != ConfigState.READY:
            raise OperationError(Issue.CONFIG_CONFLICT)


def change_configuration(
    service: MountService,
    change: Callable[[], ConfigView],
    *,
    restart: bool,
    quiesce: bool = False,
) -> tuple[ConfigView, tuple[MountObservation, ...]]:
    """Call only after explicit stop/change/restart consent and closed writers.

    Stop all retries first. Partial quiescence never invokes the mutation; stopped
    profiles stay stopped on failure. Existing transaction checks still arbitrate
    independent writers and retain backup credential generations.
    """
    with service.launch_scope() if restart else nullcontext():
        return _change_configuration(service, change, restart=restart, quiesce=quiesce)


def _change_configuration(
    service: MountService,
    change: Callable[[], ConfigView],
    *,
    restart: bool,
    quiesce: bool,
) -> tuple[ConfigView, tuple[MountObservation, ...]]:
    identities = tuple(service.processes)
    if identities and not quiesce:
        # Workloads may appear after the GUI snapshot while a request is queued.
        # A configuration-change confirmation does not authorize stopping them.
        raise OperationError(Issue.MOUNT_BUSY)
    for identity in identities:
        service.supervisor.pause(identity)
    for identity in identities:
        # A writer can still own a cache handle before rclone queues its upload.
        # Keep the filesystem available so the writer can finish and close it.
        if service.inspect(identity).writes.cache_open is True:
            raise OperationError(Issue.MOUNT_WRITES)
        result = service.stop(identity, writers_closed=True)
        if (
            result.state != MountState.STOPPED
            or result.issue != Issue.NONE
            or result.retained
        ):
            raise OperationError(Issue.MOUNT_WRITES)
    service.configurations.require_quiescent()
    view = change()
    service.publish_configuration(view)
    observations: list[MountObservation] = []
    if restart and view.state == ConfigState.READY:
        for identity in identities:
            try:
                # Fresh context includes the newly verified protection/helper.
                observations.append(service.start(identity))
            except OperationError as exc:
                observations.append(service.failed_operation(identity, exc.issue))
    return view, tuple(observations)
