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
from btclone.infrastructure.config_files import digest, observe, read
from btclone.infrastructure.config_rc import metadata
from btclone.infrastructure.config_runtime import command


def remove_password(
    service: ConfigBindingService, binding: ConfigBinding
) -> ConfigView:
    """The plaintext file is sufficient to recover removal on the next load."""
    _change_live_protection(service, binding)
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
    _change_live_protection(service, binding, new=reference)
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


def _change_live_protection(
    service: ConfigBindingService,
    binding: ConfigBinding,
    *,
    new: CredentialReference | None = None,
) -> None:
    """Recheck the backed-up bytes before handing the live file to rclone."""
    context = service.context(binding)
    if digest(read(Path(binding.path))) != binding.observation.sha256:
        raise OperationError(Issue.CONFIG_CONFLICT)
    command(
        context,
        ("config", "encryption", "set" if new is not None else "remove"),
        service.cancel,
        new=new,
    )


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
