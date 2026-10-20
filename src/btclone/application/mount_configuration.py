"""Bounded rclone-led refreshes without writes to the configuration or live remounts."""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_environment import location_context
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_rc import metadata, parse_definitions

if TYPE_CHECKING:
    from btclone.application.configurations import ConfigBindingService
    from btclone.application.mounts import MountService
    from btclone.infrastructure.mount_process import MountProcess


def failed_configuration(binding: ConfigBinding | None, issue: Issue) -> ConfigView:
    """Invalidate GUI readiness without losing the approved source identity."""
    state = {
        Issue.CONFIG_MISSING: ConfigState.MISSING,
        Issue.CONFIG_LOCKED: ConfigState.LOCKED,
        Issue.CREDENTIAL: ConfigState.LOCKED,
        Issue.CONFIG_RECOVERY: ConfigState.RECOVERY,
        Issue.CONFIG_INVALID: ConfigState.INVALID,
        Issue.CONFIG_CONFLICT: ConfigState.CHANGED,
        Issue.CONFIG_CONTEXT: ConfigState.CHANGED,
    }.get(issue, ConfigState.UNAVAILABLE)
    return ConfigView(binding, state)


def refresh(
    service: MountService,
    expected: ConfigBinding,
    *,
    process: MountProcess | None = None,
) -> ConfigView:
    """Deliver fresh public state before success or an actionable refresh failure."""
    try:
        view = _read(service.configurations, expected, process=process)
    except OperationError as exc:
        service.publish_configuration(failed_configuration(expected, exc.issue))
        raise
    except Exception:
        service.publish_configuration(ConfigView(None, ConfigState.UNAVAILABLE))
        raise
    service.publish_configuration(view)
    return view


def _read(
    service: ConfigBindingService,
    expected: ConfigBinding,
    *,
    process: MountProcess | None = None,
) -> ConfigView:
    """Validate the same source through rclone, then publish only public metadata.

    New ordinary mounts may use fresh definitions. A live process additionally
    requires compatible launch semantics and its own authenticated readback.
    No draft/transaction write or retained-write resume is ever replayed here.
    """
    with config_lease(expected.config_id):
        service.require_idle()
        before = service.repository.active()
        if before is None or (
            before.config_id,
            before.source,
            before.path,
            before.cwd,
            before.credential,
            before.location_context,
        ) != (
            expected.config_id,
            expected.source,
            expected.path,
            expected.cwd,
            expected.credential,
            expected.location_context,
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        if (
            expected.location_context
            and location_context(expected.source) != expected.location_context
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        if (
            expected.source == ConfigSourceMode.RCLONE_DEFAULT
            and str(service.discover(Path(expected.cwd))).casefold()
            != expected.path.casefold()
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        current = observe(Path(expected.path))
        if (
            replace(
                current,
                sha256=expected.observation.sha256,
                identity=expected.observation.identity,
            )
            != expected.observation
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        binding = replace(before, observation=current)
        definitions = service.definitions(binding)
        if process is not None:
            live = process.live_configuration
            if live is None or not process.alive():
                raise OperationError(Issue.CONFIG_CONFLICT)
            live.require_compatible(definitions)
            # rclone's config/dump checks its file storage for external changes.
            # A failed reload can retain old data: compare its actual readback
            # against a fresh controller, never assume RC success proves reload.
            running = parse_definitions(process.call("config/dump"))
            if running != definitions:
                raise OperationError(Issue.CONFIG_CONFLICT)
            if not process.alive():
                raise OperationError(Issue.CONFIG_CONFLICT)
        if observe(Path(expected.path)) != current:
            raise OperationError(Issue.CONFIG_CONFLICT)
        service.repository.save(binding, before)
        return service.with_remote_rows(
            ConfigView(binding, ConfigState.READY, metadata(definitions))
        )


def reconcile(service: MountService, process: MountProcess) -> ConfigBinding:
    """Attempt once per observed revision; a manual retry can request a new read."""
    live = process.live_configuration
    if live is None:
        raise OperationError(Issue.CONFIG_CONFLICT)
    observation = observe(Path(live.binding.path))
    if observation == live.binding.observation and live.issue == Issue.NONE:
        return live.binding
    if live.attempted == observation and live.issue != Issue.NONE:
        raise OperationError(live.issue)
    live.attempted = observation
    try:
        view = refresh(service, live.binding, process=process)
        if view.binding is None:
            raise OperationError(Issue.CONFIG_CONFLICT)
        live.binding = view.binding
        live.issue = Issue.NONE
        return view.binding
    except OperationError as exc:
        live.issue = exc.issue
        raise
    except Exception:
        live.issue = Issue.UNEXPECTED
        raise
