"""Prepare and validate explicit configuration copies and replacements."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4

from btclone.application.config_cleanup import cleanup_committed
from btclone.application.configurations import ConfigBindingService
from btclone.domain.config_work import WorkKind
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    CredentialReference,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import (
    commit_bytes,
    digest,
    observe,
    read,
    restricted,
    target_path,
    validate_components,
    write_private,
)
from btclone.infrastructure.config_rc import metadata
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.config_work import (
    register,
    release,
)
from btclone.infrastructure.paths import prepare_private_directory


@dataclass(frozen=True)
class PreparedConfig:
    """In-memory input for installing an explicitly requested copy."""

    before: ConfigBinding | None
    after: ConfigBinding
    candidate: Path
    candidate_hash: str
    action: str
    expected_hash: str = ""


class ConfigCommit:
    """Prepare a private copy and validate each destination before adoption."""

    def __init__(self, service: ConfigBindingService) -> None:
        self.service = service
        self.repository = service.repository
        self.cancel = service.cancel

    @contextmanager
    def prepare(
        self,
        source: ConfigBinding,
        destination: Path,
        mode: ConfigProtectionMode,
        password: str | None,
        action: str,
    ) -> Generator[tuple[PreparedConfig, dict[str, dict[str, str]]]]:
        if action != "export":
            self.service.require_quiescent()
        validate_components(destination)
        if action in {"create", "import", "export"} and destination.exists():
            raise OperationError(Issue.CONFIG_CONFLICT)
        if (
            mode != source.observation.protection or password is not None
        ) and not self.service.protection_capable():
            raise OperationError(Issue.VERSION)
        old_active = self.repository.active()
        definitions = self.service.definitions(source)
        if (
            action == "import"
            and destination.parent != Path(source.path).parent
            and any(
                "RCLONE_CONFIG_DIR" in value.upper()
                for fields in definitions.values()
                for value in fields.values()
            )
        ):
            raise OperationError(Issue.CONFIG_CONTEXT)
        stage_root = self.repository.directory / "config-transactions"
        prepare_private_directory(stage_root)
        operation = str(uuid4())
        path = stage_root / operation / "candidate.conf"
        data = read(Path(source.path))
        if action == "export" and digest(data) != source.observation.sha256:
            raise OperationError(Issue.CONFIG_CONFLICT)
        config_id = (
            source.config_id
            if action in {"restore", "restore_missing", "export"}
            else str(uuid4())
        )
        new = (
            CredentialReference.new(config_id, self.service.namespace)
            if password is not None
            else None
        )
        reference = (
            new
            if mode == ConfigProtectionMode.ENCRYPTED and new
            else source.credential
            if mode == ConfigProtectionMode.ENCRYPTED
            else None
        )
        register(
            self.repository.directory,
            path,
            WorkKind.TRANSACTION,
            contents=data,
        )
        try:
            observation = observe(path)
            after = ConfigBinding(
                config_id,
                source.source
                if action in {"restore", "restore_missing", "export"}
                else ConfigSourceMode.MANAGED_PRIVATE,
                str(destination),
                source.cwd,
                replace(
                    observation,
                    path=str(destination),
                    target=str(destination),
                    protection=mode,
                ),
                reference,
                tuple(
                    (key, value)
                    for key, value in source.location_context
                    if key != "RCLONE_CONFIG"
                    or action in {"restore", "restore_missing", "export"}
                ),
            )
            if new:
                self.repository.retain_reference(new)
                self.service.secrets.store(new, password or "")
            candidate = replace(source, path=str(path), observation=observation)
            if mode == ConfigProtectionMode.ENCRYPTED and new:
                command(
                    self.service.context(candidate),
                    ("config", "encryption", "set"),
                    self.cancel,
                    new=new,
                )
            elif (
                mode == ConfigProtectionMode.PLAINTEXT
                and source.observation.protection == ConfigProtectionMode.ENCRYPTED
            ):
                command(
                    self.service.context(candidate),
                    ("config", "encryption", "remove"),
                    self.cancel,
                )
            candidate = ConfigBinding(
                config_id,
                after.source,
                str(path),
                source.cwd,
                observe(path),
                reference,
                after.location_context,
            )
            if candidate.observation.protection != mode or not restricted(path):
                raise OperationError(Issue.CONFIG_INVALID)
            if self.service.definitions(candidate) != definitions:
                raise OperationError(Issue.CONFIG_INVALID)
            yield (
                PreparedConfig(
                    old_active,
                    replace(
                        after,
                        observation=replace(
                            candidate.observation,
                            path=str(destination),
                            target=str(destination),
                        ),
                    ),
                    path,
                    candidate.observation.sha256,
                    action,
                ),
                definitions,
            )
        finally:
            release(self.repository.directory, path, owned_only=True)

    def commit(
        self,
        prepared: PreparedConfig,
        definitions: dict[str, dict[str, str]],
    ) -> ConfigView:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        data = read(prepared.candidate)
        if digest(data) != prepared.candidate_hash:
            raise OperationError(Issue.CONFIG_CONFLICT)
        target = Path(prepared.after.path)
        if prepared.action == "restore":
            before = prepared.before
            if before is None or target != Path(before.path):
                raise OperationError(Issue.CONFIG_INVALID)
            current_target = str(target_path(target))
            if current_target != before.observation.target:
                raise OperationError(Issue.CONFIG_CONFLICT)
            commit_bytes(
                target, prepared.expected_hash or before.observation.sha256, data
            )
        else:
            write_private(target, data)
        binding = replace(prepared.after, observation=observe(target))
        if (
            binding.observation.sha256 != prepared.candidate_hash
            or self.service.definitions(binding) != definitions
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        if prepared.action != "export":
            self.repository.save(binding, prepared.before)
        # Cleanup only the exact application-owned candidate after durable commit.
        candidate = prepared.candidate
        cleanup_failed = cleanup_committed(
            self.repository.directory,
            candidate,
            expected_sha256=prepared.candidate_hash,
            remove_directory=True,
        )
        if (
            binding.source == ConfigSourceMode.RCLONE_DEFAULT
            and prepared.action != "export"
        ):
            view = self.service.reload()
        else:
            view = ConfigView(binding, ConfigState.READY, metadata(definitions))
            if prepared.action != "export":
                view = self.service.with_remote_rows(view)
        return replace(view, cleanup_failed=cleanup_failed)
