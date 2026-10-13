"""Bounded rclone operations with a held validated executable and frozen config."""

import threading
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from rclone_manager.domain.configuration import CredentialReference, LaunchContext
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from rclone_manager.infrastructure.dependencies import fingerprint
from rclone_manager.infrastructure.owned_files import held_file
from rclone_manager.infrastructure.process import run_probe


@contextmanager
def verified_executable(
    context: LaunchContext, cancel: threading.Event
) -> Generator[Path]:
    executable = Path(context.executable)
    with held_file(executable):
        if fingerprint(executable, cancel)[0] != context.executable_hash:
            raise OperationError(Issue.CHANGED)
        yield executable


def command(
    context: LaunchContext,
    arguments: tuple[str, ...],
    cancel: threading.Event,
    *,
    new: CredentialReference | None = None,
) -> bytes:
    with verified_executable(context, cancel) as executable:
        return run_probe(
            executable,
            (
                *arguments,
                *config_arguments(
                    Path(context.binding.path),
                    context.binding.credential,
                    new,
                    directory=context.state_directory,
                ),
            ),
            cancel,
            cwd=Path(context.binding.cwd),
            environment=operation_environment(context.binding.location_context),
            timeout=20,
            output_limit=65536,
            failure=Issue.CONFIG_INVALID,
        )
