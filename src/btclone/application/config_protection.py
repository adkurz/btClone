"""Direct rclone encryption changes and recovery of their password references."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigState,
    ConfigView,
    CredentialReference,
    PendingConfig,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_rc import metadata
from btclone.infrastructure.config_runtime import command


def remove_password(
    service: ConfigBindingService, binding: ConfigBinding
) -> ConfigView:
    """The plaintext file is sufficient to recover removal on the next load."""
    command(
        service.context(binding), ("config", "encryption", "remove"), service.cancel
    )
    current = service.observe_binding(binding)
    if current.observation.protection != ConfigProtectionMode.PLAINTEXT:
        raise OperationError(Issue.CONFIG_INVALID)
    return _save_protection(service, current, binding)


def set_password(
    service: ConfigBindingService, binding: ConfigBinding, password: str
) -> ConfigView:
    """Record the new credential before rclone can make it the live password."""
    reference = CredentialReference.new(binding.config_id, service.namespace)
    service.repository.retain_reference(reference)
    service.secrets.store(reference, password)
    pending = PendingConfig(
        str(uuid4()),
        binding,
        replace(
            binding,
            observation=replace(
                binding.observation, protection=ConfigProtectionMode.ENCRYPTED
            ),
            credential=reference,
        ),
        candidate="",
        candidate_hash="",
        phase="commit_intent",
        action="set_password",
    )
    service.repository.begin(pending)
    command(
        service.context(binding),
        ("config", "encryption", "set"),
        service.cancel,
        new=reference,
    )
    return _adopt_password(service, pending, service.observe_binding(pending.after))


def reconcile_password(
    service: ConfigBindingService, pending: PendingConfig
) -> ConfigView:
    """Recover the credential assignment from the current file without rewriting it."""
    service.require_quiescent()
    binding = service.observe_binding(pending.after)
    if pending.before is not None and (
        binding.observation == pending.before.observation
    ):
        service.repository.abandon()
        return service.reload()
    return _adopt_password(service, pending, binding)


def _adopt_password(
    service: ConfigBindingService, pending: PendingConfig, binding: ConfigBinding
) -> ConfigView:
    if (
        binding.observation.protection != ConfigProtectionMode.ENCRYPTED
        or binding.credential is None
    ):
        raise OperationError(Issue.CONFIG_RECOVERY)
    return _save_protection(service, binding, pending.before, clear_pending=True)


def _save_protection(
    service: ConfigBindingService,
    binding: ConfigBinding,
    before: ConfigBinding | None,
    *,
    clear_pending: bool = False,
) -> ConfigView:
    definitions = service.definitions(binding)
    if observe(Path(binding.path)) != binding.observation:
        raise OperationError(Issue.CONFIG_CONFLICT)
    service.repository.save(binding, before, clear_pending=clear_pending)
    return service.with_remote_rows(
        ConfigView(binding, ConfigState.READY, metadata(definitions))
    )
