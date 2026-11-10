"""Mode-preserving recovery transactions; no cached full-file rollback."""

from dataclasses import replace
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING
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
    PendingConfig,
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
from btclone.infrastructure.config_work import register, release
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.paths import prepare_private_directory

if TYPE_CHECKING:
    from btclone.application.config_source_snapshot import SourceSnapshot


class ConfigCommit:
    """Durable candidate preparation and checked live-file commit."""

    def __init__(self, service: ConfigBindingService) -> None:
        self.service = service
        self.repository = service.repository
        self.cancel = service.cancel

    def prepare(
        self,
        source: ConfigBinding,
        destination: Path,
        mode: ConfigProtectionMode,
        password: str | None,
        action: str,
    ) -> tuple[PendingConfig, dict[str, dict[str, str]]]:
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
        config_id = (
            source.config_id
            if action in {"replace", "restore", "restore_missing", "export"}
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
        # Validation needs a temporary RC authentication receipt as well.
        register(
            self.repository.directory,
            path,
            WorkKind.TRANSACTION,
            contents=data,
            required_slots=2,
        )
        try:
            observation = observe(path)
            after = ConfigBinding(
                config_id,
                source.source
                if action in {"replace", "restore", "restore_missing", "export"}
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
                    or action in {"replace", "restore", "restore_missing", "export"}
                ),
            )
            pending = PendingConfig(
                operation,
                old_active,
                after,
                str(path),
                observation.sha256,
                "prepared",
                action,
            )
            self.repository.begin(pending)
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
            pending = replace(
                pending,
                after=replace(
                    after,
                    observation=replace(
                        candidate.observation,
                        path=str(destination),
                        target=str(destination),
                    ),
                ),
                candidate_hash=candidate.observation.sha256,
                phase="validated",
            )
            self.repository.update(pending)
            return pending, definitions
        finally:
            release(self.repository.directory, path)

    def prepare_remote(
        self, source: SourceSnapshot
    ) -> tuple[PendingConfig, dict[str, dict[str, str]]]:
        """Stage same-mode bytes privately without recording live-write intent."""
        self.service.require_quiescent()
        binding = source.context.binding
        definitions = source.reuse(self.service, binding)
        data = read(Path(binding.path))
        source.verify_copy(self.service, binding, data)
        stage_root = self.repository.directory / "config-transactions"
        prepare_private_directory(stage_root)
        root = stage_root / "remote-drafts"
        prepare_private_directory(root)
        if len(tuple(islice(root.iterdir(), 100))) >= 100:
            raise OperationError(Issue.WORK_FILES_FULL)
        operation = str(uuid4())
        stage = root / operation
        prepare_private_directory(stage)
        path = stage / "candidate.conf"
        try:
            write_private(path, data)
            register(self.repository.directory, path, WorkKind.DRAFT)
            observation = observe(path)
            candidate = replace(binding, path=str(path), observation=observation)
            if (
                not observation.private
                or observation.protection != binding.observation.protection
                or self.service.definitions(candidate) != definitions
            ):
                raise OperationError(Issue.CONFIG_INVALID)
        except Exception:
            self._remove_remote_stage(path)
            raise
        return PendingConfig(
            operation, binding, binding, str(path), observation.sha256, "validated"
        ), definitions

    def discard_remote(self, draft: PendingConfig) -> None:
        """Remove a draft only while its candidate is outside the live journal."""
        pending = self.repository.pending()
        if pending is None or pending.candidate != draft.candidate:
            self._remove_remote_stage(Path(draft.candidate))
        else:
            release(self.repository.directory, Path(draft.candidate))

    def _remove_remote_stage(self, path: Path) -> None:
        try:
            self._dispose_remote_stage(path)
        finally:
            release(self.repository.directory, path)

    @staticmethod
    def _dispose_remote_stage(path: Path) -> None:
        try:
            path.parent.lstat()
        except FileNotFoundError:
            return
        try:
            path.lstat()
        except FileNotFoundError:
            pass
        else:
            dispose_leaf(path)
        dispose_leaf(path.parent, directory=True)

    def commit(
        self,
        pending: PendingConfig,
        definitions: dict[str, dict[str, str]],
        *,
        remote_draft: bool = False,
    ) -> ConfigView:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        data = read(Path(pending.candidate))
        if digest(data) != pending.candidate_hash:
            raise OperationError(Issue.CONFIG_CONFLICT)
        target = Path(pending.after.path)
        pending = replace(pending, phase="commit_intent")
        if remote_draft:
            self.repository.begin(pending)
        else:
            self.repository.update(pending)
        if pending.action in {"replace", "restore"}:
            before = pending.before
            if before is None or target != Path(before.path):
                raise OperationError(Issue.CONFIG_RECOVERY)
            current_target = str(target_path(target))
            if current_target != before.observation.target:
                raise OperationError(Issue.CONFIG_CONFLICT)
            commit_bytes(
                target, pending.expected_hash or before.observation.sha256, data
            )
        else:
            write_private(target, data)
        binding = replace(pending.after, observation=observe(target))
        if (
            binding.observation.sha256 != pending.candidate_hash
            or self.service.definitions(binding) != definitions
        ):
            raise OperationError(Issue.CONFIG_RECOVERY)
        self.repository.update(replace(pending, phase="written", after=binding))
        if pending.action == "export":
            self.repository.abandon()
        else:
            self.repository.save(binding, pending.before, clear_pending=True)
        # Cleanup only the exact application-owned candidate after durable commit.
        candidate = Path(pending.candidate)
        cleanup_failed = cleanup_committed(
            self.repository.directory,
            candidate,
            expected_sha256=pending.candidate_hash,
            remove_directory=(
                remote_draft
                or candidate.parent
                == self.repository.directory
                / "config-transactions"
                / pending.operation_id
            ),
        )
        if (
            binding.source == ConfigSourceMode.RCLONE_DEFAULT
            and pending.action != "export"
        ):
            view = self.service.reload()
        else:
            view = ConfigView(binding, ConfigState.READY, metadata(definitions))
            if pending.action != "export":
                view = self.service.with_remote_rows(view)
        return replace(view, cleanup_failed=cleanup_failed)
