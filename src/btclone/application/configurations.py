"""Source binding and read-only validation. All public workflows run on one worker."""

import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    CredentialReference,
    LaunchContext,
    PendingConfig,
    SecretStore,
)
from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.infrastructure.config_environment import location_context
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_locator import ConfigLocator
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_rc import ConfigController, metadata
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.executable_lease import executable_lease
from btclone.infrastructure.process import run_probe
from btclone.infrastructure.remote_repository import RemoteRepository


class ConfigBindingService:
    """No implicit source switch, creation, password rotation or downgrade."""

    def __init__(
        self,
        repository: ConfigRepository,
        secrets: SecretStore,
        cancel: threading.Event,
        private_directory: Path,
        *,
        namespace: str = "btClone",
    ) -> None:
        self.repository, self.secrets, self.cancel = repository, secrets, cancel
        self.private_directory = private_directory
        self.namespace = namespace
        self.executable: Assessment | None = None
        self.protection_available = False
        self._capability_hash = ""
        self.guards = WorkloadGuards()
        self.workloads = self.guards.active
        self.running_mounts = self.guards.running_mounts
        self.remote_referenced = self.guards.remote_referenced
        self.remote_recovering = self.guards.remote_recovering

    def require_quiescent(self) -> None:
        """Mounts may refresh tokens: never replace their source or protection."""
        if self.workloads():
            raise OperationError(Issue.MOUNT_BUSY)

    def require_remote_write_idle(self, *, creating: bool) -> None:
        """An additive write may share the configuration with existing mounts."""
        if not creating:
            self.require_quiescent()
        elif self.guards.transfers_active():
            raise OperationError(Issue.REMOTE_CREATE_TRANSFER)

    def protection_capable(self) -> bool:
        """Verify the selected binary's commands before offering conversion."""
        selected = self.executable
        if selected is None or selected.state != State.READY:
            self.protection_available = False
            return False
        if selected.sha256 == self._capability_hash and self.protection_available:
            return self.protection_available
        from btclone.infrastructure.owned_files import held_file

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
        with executable_lease(Path(selected.path), selected.sha256, self.cancel):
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
            is_preview=True,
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
        with config_lease(binding.config_id):
            self.require_quiescent()
            self.require_idle()
            old = self.repository.active()
            view = self.validate_selection(binding, password)
            if view.binding is None:
                raise OperationError(Issue.CONFIG_INVALID)
            self.repository.save(view.binding, old)
            return self.with_remote_rows(view)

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
        return ConfigView(
            binding, ConfigState.READY, metadata(definitions), is_preview=True
        )

    def service_check_binding(self, binding: ConfigBinding) -> None:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    def require_idle(self) -> None:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if self.repository.pending():
            raise OperationError(Issue.CONFIG_RECOVERY)

    def with_remote_rows(self, view: ConfigView) -> ConfigView:
        """Finish a fresh active read on the worker; retain no config values.

        Call only after rclone readback and the active binding's durable save.
        Recheck the source/revision/executable before reconciling public metadata,
        and the file again afterward. No result authorizes a later edit or Save.
        """
        if view.state != ConfigState.READY or view.binding is None:
            return view
        binding = self.verified_active()
        if binding != view.binding:
            raise OperationError(Issue.CONFIG_CONFLICT)
        rows = RemoteRepository(self.repository).refresh_metadata(
            binding.config_id, binding.observation.sha256, view.remotes
        )
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        return replace(view, remote_rows=rows, is_preview=False)

    def reload(self, *, startup: bool = False) -> ConfigView:
        self.protection_capable()
        binding = self.repository.active()
        pending = self.repository.pending()
        if pending is not None and not (
            startup
            and binding is not None
            and self._retire_legacy_draft(binding, pending)
        ):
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
            return self.with_remote_rows(
                ConfigView(refreshed, ConfigState.READY, metadata(definitions))
            )
        except OperationError as exc:
            states = {
                Issue.CONFIG_MISSING: ConfigState.MISSING,
                Issue.CONFIG_LOCKED: ConfigState.LOCKED,
                Issue.CREDENTIAL: ConfigState.LOCKED,
                Issue.CONFIG_INVALID: ConfigState.INVALID,
                Issue.CONFIG_CONFLICT: ConfigState.CHANGED,
            }
            return ConfigView(binding, states.get(exc.issue, ConfigState.UNAVAILABLE))

    def _retire_legacy_draft(
        self, binding: ConfigBinding, pending: PendingConfig
    ) -> bool:
        """Retire a pre-intent same-binding edit while preserving recovery evidence."""
        if (
            pending.phase not in {"prepared", "validated"}
            or pending.action != "replace"
            or pending.before != binding
            or pending.after.path != binding.path
            or pending.after.observation.protection != binding.observation.protection
            or replace(pending.after, observation=binding.observation) != binding
        ):
            return False
        try:
            with config_lease(binding.config_id):
                if (
                    self.repository.active() != binding
                    or self.repository.pending() != pending
                ):
                    return False
                self.observe_binding(binding)
                self.repository.abandon()
        except OperationError:
            return False
        return True

    def verified_active(self, *, fresh_revision: bool = False) -> ConfigBinding:
        self.require_idle()
        binding = self.repository.active()
        if binding is None:
            raise OperationError(Issue.CONFIG_MISSING)
        return self.observe_binding(binding, fresh_revision=fresh_revision)

    def observe_binding(
        self, binding: ConfigBinding, *, fresh_revision: bool = False
    ) -> ConfigBinding:
        """Verify the approved source and optionally observe a normal rclone save."""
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
        current = observe(Path(binding.path))
        compared = current
        if fresh_revision:
            compared = replace(
                current,
                sha256=binding.observation.sha256,
                identity=binding.observation.identity,
            )
        if compared != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        with verified_executable(self.context(binding), self.cancel):
            return replace(binding, observation=current)
