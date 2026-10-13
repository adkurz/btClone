"""Source binding and read-only validation. All public workflows run on one worker."""

import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from rclone_manager.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    CredentialReference,
    LaunchContext,
    SecretStore,
)
from rclone_manager.domain.models import Assessment, Issue, OperationError, State
from rclone_manager.infrastructure.config_environment import location_context
from rclone_manager.infrastructure.config_files import observe
from rclone_manager.infrastructure.config_locator import ConfigLocator
from rclone_manager.infrastructure.config_rc import ConfigController, metadata
from rclone_manager.infrastructure.config_repository import ConfigRepository
from rclone_manager.infrastructure.config_runtime import verified_executable
from rclone_manager.infrastructure.process import run_probe


class ConfigBindingService:
    """No implicit source switch, creation, password rotation or downgrade."""

    def __init__(
        self,
        repository: ConfigRepository,
        secrets: SecretStore,
        cancel: threading.Event,
        private_directory: Path,
        *,
        namespace: str = "RcloneManager",
    ) -> None:
        self.repository, self.secrets, self.cancel = repository, secrets, cancel
        self.private_directory, self.namespace = private_directory, namespace
        self.executable: Assessment | None = None
        self.protection_available = False
        self._capability_hash = ""

    def protection_capable(self) -> bool:
        """Verify the selected binary's commands before offering conversion."""
        selected = self.executable
        if selected is None or selected.state != State.READY:
            self.protection_available = False
            return False
        if selected.sha256 == self._capability_hash and self.protection_available:
            return self.protection_available
        from rclone_manager.infrastructure.owned_files import held_file

        with held_file(Path(selected.path)):
            try:
                for action in ("set", "remove"):
                    output = run_probe(
                        Path(selected.path),
                        ("config", "encryption", action, "--help"),
                        self.cancel,
                    )
                    if (
                        f"rclone config encryption {action} [flags]".encode("ascii")
                        not in output
                        or b"--password-command" not in output
                    ):
                        raise OperationError(Issue.VERSION)
                self.protection_available = True
            except OperationError:
                self.protection_available = False
        self._capability_hash = selected.sha256
        return self.protection_available

    def context(self, binding: ConfigBinding) -> LaunchContext:
        selected = self.executable
        if selected is None or selected.state != State.READY:
            raise OperationError(Issue.CHECK_FAILED)
        return LaunchContext(
            selected.path, selected.sha256, binding, str(self.repository.directory)
        )

    def discover(self, cwd: Path) -> Path:
        # Use a binding only for executable verification; locator supplies no config.
        selected = self.executable
        if selected is None or selected.state != State.READY:
            raise OperationError(Issue.CHECK_FAILED)
        from rclone_manager.infrastructure.dependencies import fingerprint
        from rclone_manager.infrastructure.owned_files import held_file

        with held_file(Path(selected.path)):
            if fingerprint(Path(selected.path), self.cancel)[0] != selected.sha256:
                raise OperationError(Issue.CHANGED)
            return ConfigLocator(Path(selected.path), cwd, self.cancel).discover()

    def inspect(
        self, path: Path, source: ConfigSourceMode, cwd: Path | None = None
    ) -> ConfigView:
        observation = observe(path)
        previous = self.repository.identity(str(path))
        binding = ConfigBinding(
            previous.config_id if previous else str(uuid4()),
            source,
            str(path),
            str(cwd or path.parent),
            observation,
            previous.credential
            if previous and previous.observation.protection == observation.protection
            else None,
            location_context(source),
        )
        return ConfigView(
            binding,
            ConfigState.LOCKED
            if observation.protection == ConfigProtectionMode.ENCRYPTED
            else ConfigState.READY,
        )

    def definitions(self, binding: ConfigBinding) -> dict[str, dict[str, str]]:
        if binding.observation.protection == ConfigProtectionMode.ENCRYPTED:
            if binding.credential is None:
                raise OperationError(Issue.CONFIG_LOCKED)
            # Fail before launching if Credential Manager is missing/unavailable.
            self.secrets.retrieve(binding.credential)
        with ConfigController(
            self.context(binding),
            self.repository.directory / "config-runtime",
            self.cancel,
        ).running() as controller:
            result = controller.definitions()
        current = observe(Path(binding.path))
        if (
            current.sha256 != binding.observation.sha256
            or current.target != binding.observation.target
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        return result

    def accept(self, binding: ConfigBinding, password: str | None = None) -> ConfigView:
        """Called after source/protection consent. Opening never alters source bytes."""
        from rclone_manager.infrastructure.config_lock import config_lease

        with config_lease(binding.config_id):
            self.require_idle()
            old = self.repository.active()
            view = self.validate_selection(binding, password)
            if view.binding is None:
                raise OperationError(Issue.CONFIG_INVALID)
            self.repository.save(view.binding, old)
            return view

    def validate_selection(
        self, binding: ConfigBinding, password: str | None = None
    ) -> ConfigView:
        """Validate an optional import/restore without replacing the active source."""
        self.service_check_binding(binding)
        self.protection_capable()
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        if (
            binding.observation.protection == ConfigProtectionMode.ENCRYPTED
            and password is not None
        ):
            reference = CredentialReference.new(binding.config_id, self.namespace)
            self.repository.retain_reference(reference)
            self.secrets.store(reference, password)
            binding = replace(binding, credential=reference)
            # Candidate entries are retained on uncertainty; exact reference is
            # recorded before unlock so recovery can identify it without secrets.
        definitions = self.definitions(binding)
        return ConfigView(binding, ConfigState.READY, metadata(definitions))

    def service_check_binding(self, binding: ConfigBinding) -> None:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    def require_idle(self) -> None:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if self.repository.pending():
            raise OperationError(Issue.CONFIG_RECOVERY)

    def reload(self, *, startup: bool = False) -> ConfigView:
        self.protection_capable()
        binding = self.repository.active()
        if self.repository.pending():
            return ConfigView(binding, ConfigState.RECOVERY)
        if binding is None:
            legacy = self.private_directory / "rclone.conf"
            if legacy.exists():
                # Offer the previous private installation for explicit adoption;
                # never replace it with a newly discovered default or copy it.
                preview = self.inspect(legacy, ConfigSourceMode.MANAGED_PRIVATE)
                return replace(preview, state=ConfigState.CHANGED)
            return ConfigView(None, ConfigState.MISSING)
        try:
            if binding.source == ConfigSourceMode.RCLONE_DEFAULT:
                discovered = self.discover(Path(binding.cwd))
                if str(discovered).casefold() != binding.path.casefold():
                    return ConfigView(
                        binding, ConfigState.CHANGED, discovered_path=str(discovered)
                    )
            if (
                binding.location_context
                and binding.location_context != location_context(binding.source)
            ):
                return ConfigView(binding, ConfigState.CHANGED)
            current = observe(Path(binding.path))
            if current.protection != binding.observation.protection:
                return ConfigView(binding, ConfigState.CHANGED)
            if startup and current.sha256 != binding.observation.sha256:
                return ConfigView(binding, ConfigState.CHANGED)
            refreshed = replace(binding, observation=current)
            definitions = self.definitions(refreshed)
            self.repository.save(refreshed, binding)
            return ConfigView(refreshed, ConfigState.READY, metadata(definitions))
        except OperationError as exc:
            states = {
                Issue.CONFIG_MISSING: ConfigState.MISSING,
                Issue.CONFIG_LOCKED: ConfigState.LOCKED,
                Issue.CREDENTIAL: ConfigState.LOCKED,
                Issue.CONFIG_INVALID: ConfigState.INVALID,
                Issue.CONFIG_CONFLICT: ConfigState.CHANGED,
            }
            return ConfigView(binding, states.get(exc.issue, ConfigState.UNAVAILABLE))

    def verified_active(self) -> ConfigBinding:
        self.require_idle()
        binding = self.repository.active()
        if binding is None:
            raise OperationError(Issue.CONFIG_MISSING)
        if binding.location_context and binding.location_context != location_context(
            binding.source
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        if (
            binding.source == ConfigSourceMode.RCLONE_DEFAULT
            and str(self.discover(Path(binding.cwd))).casefold()
            != binding.path.casefold()
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        with verified_executable(self.context(binding), self.cancel):
            pass
        return binding
