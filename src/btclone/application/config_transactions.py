"""Mode-preserving recovery transactions; no cached full-file rollback."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from btclone.application.config_cleanup import cleanup_committed
from btclone.application.config_commit import ConfigCommit
from btclone.application.config_serialization import quiescent, serialized
from btclone.application.configurations import ConfigBindingService
from btclone.domain.config_work import WorkKind
from btclone.domain.configuration import (
    ConfigBackup,
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    CredentialReference,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_environment import location_context
from btclone.infrastructure.config_files import (
    digest,
    observe,
    read,
    write_private,
)
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_rc import metadata
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.config_work import register, release
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.paths import prepare_private_directory


class ConfigTransactions:
    """Candidates are private; held-target comparison excludes concurrent writes.

    Workload checks belong to the calling workflow; controllers are call-scoped.
    Independent clients must still pause writers; manager locks cannot own them.
    Intent remains durable on uncertain/partial writes; recovery never retries a
    mutation or restores stale bytes automatically.
    """

    def __init__(self, service: ConfigBindingService) -> None:
        self.service = service
        self.repository = service.repository
        self.cancel = service.cancel
        self.commit = ConfigCommit(service)

    @serialized
    def backup(
        self, binding: ConfigBinding | None = None, *, preserve: Path | None = None
    ) -> ConfigBackup:
        return self.backup_revision(
            binding or self.service.verified_active(), preserve=preserve
        )

    def backup_revision(
        self, binding: ConfigBinding, *, preserve: Path | None = None
    ) -> ConfigBackup:
        """Back up the verified revision while the caller holds its config lease."""
        self.service.require_idle()
        root = self.repository.directory / "config-backups"
        prepare_private_directory(root)
        directory = root / binding.config_id
        prepare_private_directory(directory)
        identity = str(uuid4())
        path = directory / f"{identity}.conf"
        data = read(Path(binding.path))
        if digest(data) != binding.observation.sha256:
            raise OperationError(Issue.CONFIG_CONFLICT)
        write_private(path, data)
        if read(path) != data:
            raise OperationError(Issue.CONFIG_INVALID)
        backup = ConfigBackup(
            identity, binding, str(path), digest(data), datetime.now(UTC).isoformat()
        )
        try:
            self.repository.add_backup(backup, preserve=preserve)
        except Exception:
            # Registration rolled back. Do not accumulate an untracked new copy.
            dispose_leaf(path, expected_sha256=backup.sha256)
            raise
        return backup

    @quiescent
    def change_protection(
        self, mode: ConfigProtectionMode, password: str | None = None
    ) -> ConfigView:
        binding = self.service.verified_active()
        self.backup(binding)
        pending, definitions = self.commit.prepare(
            binding, Path(binding.path), mode, password, "replace"
        )
        return self.commit.commit(pending, definitions)

    @quiescent
    def save(self) -> ConfigView:
        """Explicit rclone save from a fresh candidate, preserving every field."""
        binding = self.service.verified_active()
        self.backup(binding)
        pending, definitions = self.commit.prepare(
            binding, Path(binding.path), binding.observation.protection, None, "replace"
        )
        candidate = replace(
            binding,
            path=pending.candidate,
            observation=observe(Path(pending.candidate)),
        )
        command(self.service.context(candidate), ("config", "touch"), self.cancel)
        candidate = replace(candidate, observation=observe(Path(pending.candidate)))
        if self.service.definitions(candidate) != definitions:
            raise OperationError(Issue.CONFIG_INVALID)
        pending = replace(
            pending,
            candidate_hash=candidate.observation.sha256,
            after=replace(
                pending.after,
                observation=replace(
                    candidate.observation,
                    path=binding.path,
                    target=binding.observation.target,
                ),
            ),
        )
        self.repository.update(pending)
        return self.commit.commit(pending, definitions)

    @quiescent
    def import_copy(
        self,
        source: ConfigBinding,
        mode: ConfigProtectionMode,
        password: str | None = None,
    ) -> ConfigView:
        self.service.require_idle()
        prepare_private_directory(self.service.private_directory)
        destination = self.service.private_directory / f"{uuid4()}.conf"
        # An encrypted copy keeps its password by default, but belongs to a new
        # logical config UUID and therefore needs its own verified generation.
        if (
            mode == ConfigProtectionMode.ENCRYPTED
            and password is None
            and source.credential
        ):
            password = self.service.secrets.retrieve(source.credential)
        pending, definitions = self.commit.prepare(
            source, destination, mode, password, "import"
        )
        return self.commit.commit(pending, definitions)

    @quiescent
    def create(
        self,
        destination: Path | None,
        source: ConfigSourceMode,
        mode: ConfigProtectionMode,
        password: str | None = None,
        cwd: Path | None = None,
    ) -> ConfigView:
        self.service.require_idle()
        if destination is None:
            prepare_private_directory(self.service.private_directory)
            destination = self.service.private_directory / f"{uuid4()}.conf"
        if destination.exists():
            raise OperationError(Issue.CONFIG_CONFLICT)
        if self.repository.identity(str(destination)):
            raise OperationError(Issue.CONFIG_RECOVERY)
        stage_root = self.repository.directory / "config-runtime"
        prepare_private_directory(stage_root)
        seed = stage_root / f"empty-{uuid4()}.conf"
        register(self.repository.directory, seed, WorkKind.SEED, contents=b"")
        binding = ConfigBinding(
            str(uuid4()),
            source,
            str(seed),
            str(cwd or destination.parent),
            observe(seed),
            location_context=location_context(source),
        )
        view: ConfigView | None = None
        cleanup_failed = False
        try:
            command(self.service.context(binding), ("config", "touch"), self.cancel)
            pending, definitions = self.commit.prepare(
                binding, destination, mode, password, "create"
            )
            pending = replace(
                pending,
                after=replace(
                    pending.after,
                    source=source,
                    location_context=binding.location_context,
                ),
            )
            self.repository.update(pending)
            view = self.commit.commit(pending, definitions)
        finally:
            if view is None:
                try:
                    dispose_leaf(seed)
                finally:
                    release(self.repository.directory, seed)
            else:
                cleanup_failed = cleanup_committed(self.repository.directory, seed)
        return replace(view, cleanup_failed=view.cleanup_failed or cleanup_failed)

    @serialized
    def export(
        self, destination: Path, mode: ConfigProtectionMode, password: str | None = None
    ) -> ConfigView:
        binding = self.service.verified_active()
        pending, definitions = self.commit.prepare(
            binding, destination, mode, password, "export"
        )
        return self.commit.commit(pending, definitions)

    @quiescent
    def restore(
        self,
        source: ConfigBinding,
        mode: ConfigProtectionMode | None = None,
        password: str | None = None,
    ) -> ConfigView:
        binding = self.service.verified_active()
        self.backup(binding, preserve=Path(source.path))
        # Restore keeps the active logical identity; backup credentials already
        # belong to it for manager backups. External restores re-register first.
        if source.credential and source.credential.config_id != binding.config_id:
            reference = CredentialReference.new(
                binding.config_id, self.service.namespace
            )
            self.repository.retain_reference(reference)
            self.service.secrets.store(
                reference, self.service.secrets.retrieve(source.credential)
            )
            source = replace(source, config_id=binding.config_id, credential=reference)
        else:
            source = replace(source, config_id=binding.config_id)
        pending, definitions = self.commit.prepare(
            source,
            Path(binding.path),
            mode or source.observation.protection,
            password,
            "restore",
        )
        pending = replace(
            pending,
            after=replace(
                pending.after,
                source=binding.source,
                cwd=binding.cwd,
                location_context=binding.location_context,
            ),
        )
        self.repository.update(pending)
        return self.commit.commit(pending, definitions)

    def backup_source(self, backup: ConfigBackup) -> ConfigBinding:
        if backup not in self.repository.backups():
            raise OperationError(Issue.CONFIG_INVALID)
        path = Path(backup.path)
        expected = (
            self.repository.directory
            / "config-backups"
            / backup.binding.config_id
            / f"{backup.backup_id}.conf"
        )
        if path != expected:
            raise OperationError(Issue.CONFIG_INVALID)
        observation = observe(path)
        if (
            Path(observation.target) != expected
            or observation.sha256 != backup.sha256
            or not observation.private
            or observation.protection != backup.binding.observation.protection
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        return replace(backup.binding, path=str(path), observation=observation)

    @serialized
    def delete_backup(self, backup: ConfigBackup) -> None:
        self.service.require_idle()
        self.backup_source(backup)
        self.repository.delete_backup(backup)

    @serialized
    def retire_reference(self, reference: CredentialReference) -> None:
        """Exclude source adoption while checking and deleting an unused generation."""
        with config_lease(reference.config_id):
            self.service.require_idle()
            if (
                reference.namespace != self.service.namespace
                or reference not in self.repository.references()
                or self.repository.reference_in_use(reference)
            ):
                raise OperationError(Issue.CONFIG_RECOVERY)
            self.service.secrets.delete(reference)
            self.repository.forget_reference(reference)

    @serialized
    def register_backup_password(
        self, backup: ConfigBackup, password: str
    ) -> ConfigBackup:
        """Keep the validated new generation protected until its backup owns it."""
        with config_lease(backup.binding.config_id):
            source = self.backup_source(backup)
            if source.observation.protection != ConfigProtectionMode.ENCRYPTED:
                raise OperationError(Issue.CONFIG_INVALID)
            validated = self.service.validate_selection(source, password).binding
            if validated is None or validated.credential is None:
                raise OperationError(Issue.CONFIG_LOCKED)
            return self.repository.rebind_backup(backup, validated.credential)

    @serialized
    def reconcile(self) -> ConfigView:
        """Explicit retry: adopt only exact validated bytes, never overwrite a file."""
        pending = self.repository.pending()
        if pending is None:
            return self.service.reload()
        if pending.phase in {"prepared", "validated"}:
            # It is proven that this attempt did not enter live-write intent.
            self.repository.abandon()
            return self.service.reload()
        # Remote transactions already checked mount dependencies before entering
        # intent. Finish their metadata without changing the approved source.
        scoped_remote_write = (
            pending.action == "replace"
            and pending.remote_updates is not None
            and pending.before is not None
            and replace(pending.after, observation=pending.before.observation)
            == pending.before
        )
        if pending.action != "export" and not scoped_remote_write:
            self.service.require_quiescent()
        path = Path(pending.after.path)
        try:
            current = observe(path)
        except OperationError as exc:
            if exc.issue == Issue.CONFIG_MISSING and pending.action in {
                "create",
                "import",
                "export",
                "restore_missing",
            }:
                self.repository.abandon()
                return self.service.reload()
            raise
        if current.sha256 == pending.candidate_hash:
            binding = replace(pending.after, observation=current)
            definitions = self.service.definitions(binding)
            if observe(path) != current:
                raise OperationError(Issue.CONFIG_CONFLICT)
            if pending.action == "export":
                self.repository.abandon()
                return self.service.reload()
            self.repository.save(binding, pending.before, clear_pending=True)
            return self.service.with_remote_rows(
                ConfigView(binding, ConfigState.READY, metadata(definitions))
            )
        if (
            pending.before
            and path == Path(pending.before.path)
            and current.sha256 == pending.before.observation.sha256
        ):
            self.repository.abandon()
            return self.service.reload()
        raise OperationError(Issue.CONFIG_RECOVERY)

    @quiescent
    def recover_backup(
        self,
        backup: ConfigBackup,
        mode: ConfigProtectionMode | None = None,
        password: str | None = None,
    ) -> ConfigView:
        """Explicit replacement of unresolved bytes after a fresh exact comparison.

        Preserve the damaged/newer bytes as a restricted recovery artifact before
        retiring the prior journal. The user's shared-file confirmation authorizes
        this restore, rather than granting authority to an old observation.
        """
        active = self.repository.active()
        if active is None or backup.binding.config_id != active.config_id:
            raise OperationError(Issue.CONFIG_RECOVERY)
        source = self.backup_source(backup)
        missing = False
        try:
            data = read(Path(active.path))
        except OperationError as exc:
            if exc.issue != Issue.CONFIG_MISSING:
                raise
            missing = True
            data = b""
        recovery = self.repository.directory / "config-transactions"
        prepare_private_directory(recovery)
        if not missing:
            write_private(recovery / f"preserved-{uuid4()}.incomplete", data)
        if self.repository.pending():
            self.repository.abandon()
        pending, definitions = self.commit.prepare(
            source,
            Path(active.path),
            mode or source.observation.protection,
            password,
            "restore_missing" if missing else "restore",
        )
        pending = replace(
            pending,
            expected_hash=digest(data),
            after=replace(
                pending.after,
                source=active.source,
                cwd=active.cwd,
                location_context=active.location_context,
            ),
        )
        self.repository.update(pending)
        return self.commit.commit(pending, definitions)
