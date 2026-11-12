"""Operation-scoped source readback for same-mode remote draft preparation."""

import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    LaunchContext,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_environment import (
    location_context,
    operation_environment,
)
from btclone.infrastructure.config_files import digest, observe
from btclone.infrastructure.config_runtime import verified_executable


@dataclass(frozen=True)
class SourceSnapshot:
    """Readback authority expires before the worker returns to a dialog.

    Copies share the expiry flag and private dictionary, so copying this object
    cannot extend its lifetime. Returned dictionaries are independent: setup's
    existing before-state must survive disposal without becoming a reusable read.
    """

    context: LaunchContext = field(repr=False)
    _service: ConfigBindingService = field(repr=False)
    _stored: ConfigBinding = field(repr=False)
    _definitions: dict[str, dict[str, str]] = field(repr=False)
    _environment: tuple[tuple[str, str], ...] = field(repr=False)
    _owner: threading.Thread = field(
        default_factory=threading.current_thread, repr=False
    )
    _expired: threading.Event = field(default_factory=threading.Event, repr=False)

    def definitions(self) -> dict[str, dict[str, str]]:
        """Return an isolated in-memory view, never a diagnostic or UI value."""
        self._scope()
        return {name: dict(values) for name, values in self._definitions.items()}

    def _scope(self) -> None:
        if self._expired.is_set() or self._owner is not threading.current_thread():
            raise OperationError(Issue.CONFIG_CONFLICT)
        self._service.service_check_binding(self.context.binding)

    def validate(self, service: ConfigBindingService, binding: ConfigBinding) -> None:
        """Reject a different owner, binding, executable or launch environment."""
        self._scope()
        if (
            service is not self._service
            or binding != self.context.binding
            or service.context(binding) != self.context
            or service.repository.active() != self._stored
            or (
                binding.location_context
                and binding.location_context != location_context(binding.source)
            )
            or tuple(sorted(operation_environment(binding.location_context).items()))
            != self._environment
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)

    def reuse(
        self, service: ConfigBindingService, binding: ConfigBinding
    ) -> dict[str, dict[str, str]]:
        """Recheck live authority without a second rclone source dump."""
        self._verify_current(service, binding)
        return self.definitions()

    def _verify_current(
        self, service: ConfigBindingService, binding: ConfigBinding
    ) -> None:
        self.validate(service, binding)
        service.require_idle()
        # Default discovery already ran inside this same config lease. The
        # removed source dump did not rediscover it either. Keep its actual
        # executable/credential checks and strengthen the file identity check.
        with verified_executable(self.context, service.cancel):
            if observe(Path(binding.path)) != binding.observation:
                raise OperationError(Issue.CONFIG_CONFLICT)
            if binding.observation.protection == ConfigProtectionMode.ENCRYPTED:
                if binding.credential is None:
                    raise OperationError(Issue.CONFIG_LOCKED)
                # Prior unlock cannot prove the credential still exists.
                service.secrets.retrieve(binding.credential)

    def verify_copy(
        self, service: ConfigBindingService, binding: ConfigBinding, data: bytes
    ) -> None:
        """Reject changed source identity or bytes before creating a candidate."""
        self.validate(service, binding)
        if (
            digest(data) != binding.observation.sha256
            or observe(Path(binding.path)) != binding.observation
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)

    def adopt_revision(self) -> None:
        """Record a freshly read revision after the caller validates its scope."""
        binding = self.context.binding
        if binding != self._stored:
            self._verify_current(self._service, binding)
            self._service.repository.save(binding, self._stored)

    def close(self) -> None:
        """Expire all copies and release this scope's secret-bearing readback."""
        self._expired.set()
        for values in self._definitions.values():
            values.clear()
        self._definitions.clear()


@contextmanager
def source_snapshot(
    service: ConfigBindingService,
    expected: ConfigBinding,
    *,
    fresh_revision: bool = False,
) -> Generator[SourceSnapshot]:
    """Read once inside the config lease; dispose on return, failure or cancel."""
    service.require_idle()
    if service.repository.active() != expected:
        raise OperationError(Issue.CONFIG_CONFLICT)
    binding = service.observe_binding(expected, fresh_revision=fresh_revision)
    context = service.context(binding)
    environment = tuple(sorted(operation_environment(binding.location_context).items()))
    snapshot = SourceSnapshot(
        context,
        service,
        expected,
        service.definitions(binding),
        environment,
    )
    try:
        snapshot.validate(service, binding)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        yield snapshot
    finally:
        snapshot.close()
