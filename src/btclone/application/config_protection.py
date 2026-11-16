"""Direct rclone encryption changes with verified password references."""

from dataclasses import replace
from pathlib import Path

from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigState,
    ConfigView,
    CredentialReference,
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
    """Store the new credential for rclone and adopt it after a successful readback."""
    reference = CredentialReference.new(binding.config_id, service.namespace)
    service.repository.retain_reference(reference)
    service.secrets.store(reference, password)
    command(
        service.context(binding),
        ("config", "encryption", "set"),
        service.cancel,
        new=reference,
    )
    encrypted = replace(
        binding,
        observation=replace(
            binding.observation, protection=ConfigProtectionMode.ENCRYPTED
        ),
        credential=reference,
    )
    current = service.observe_binding(encrypted)
    if current.observation.protection != ConfigProtectionMode.ENCRYPTED:
        raise OperationError(Issue.CONFIG_INVALID)
    return _save_protection(service, current, binding)


def _save_protection(
    service: ConfigBindingService,
    binding: ConfigBinding,
    before: ConfigBinding,
) -> ConfigView:
    definitions = service.definitions(binding)
    if observe(Path(binding.path)) != binding.observation:
        raise OperationError(Issue.CONFIG_CONFLICT)
    service.repository.save(binding, before)
    return service.with_remote_rows(
        ConfigView(binding, ConfigState.READY, metadata(definitions))
    )
