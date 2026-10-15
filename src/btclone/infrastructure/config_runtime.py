"""Bounded rclone operations with a held validated executable and frozen config."""

import threading
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from btclone.domain.configuration import CredentialReference, LaunchContext
from btclone.domain.models import Issue
from btclone.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from btclone.infrastructure.executable_lease import executable_lease
from btclone.infrastructure.process import run_probe


@contextmanager
def verified_executable(
    context: LaunchContext, cancel: threading.Event
) -> Generator[Path]:
    with executable_lease(
        Path(context.executable), context.executable_hash, cancel
    ) as executable:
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
