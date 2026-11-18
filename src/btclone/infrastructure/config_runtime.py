"""Bounded rclone operations with a held validated executable and frozen config."""

import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

from btclone.domain.configuration import CredentialReference, LaunchContext
from btclone.domain.models import Issue
from btclone.infrastructure.config_environment import (
    config_arguments,
    operation_environment,
)
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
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
    respond: Callable[[bytearray], bytes | None] | None = None,
) -> bytes:
    with verified_executable(context, cancel) as executable:
        output = run_probe(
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
            output_limit=CONFIG_SIZE_LIMIT if respond else 65536,
            failure=Issue.CONFIG_INVALID,
            **({"respond": respond} if respond is not None else {}),
        )
        if arguments in {
            ("config", "edit"),
            ("config", "touch"),
            ("config", "encryption", "set"),
            ("config", "encryption", "remove"),
        }:
            from btclone.infrastructure.config_rc import check_config_save_log

            check_config_save_log(output)
        return output
