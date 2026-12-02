"""Configuration copies, backups and explicit recovery from the current file."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from btclone.application.config_cleanup import cleanup_committed
from btclone.application.config_commit import ConfigCommit
from btclone.application.config_protection import (
    remove_password,
    set_password,
)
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
    observe_backup,
    read,
    write_private,
)
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.config_work import (
    dispose_empty_rclone_backups,
    register,
    release,
)
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.paths import prepare_private_directory


class ConfigTransactions:
    """Candidates are private; held-target comparison excludes concurrent writes.

    Workload checks belong to the calling workflow; controllers are call-scoped.
    Independent clients must still pause writers; manager locks cannot own them.
    Explicit recovery preserves the current bytes before restoring a backup.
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
        self.service.check_cancelled()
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
        """Let rclone change the protection of the selected configuration in place."""
        view = self.service.reload()
        binding = view.binding
        if view.state != ConfigState.READY or binding is None:
            self.service.verified_active()
            raise OperationError(Issue.CONFIG_INVALID)
        if mode == binding.observation.protection and (
            mode == ConfigProtectionMode.PLAINTEXT or password is None
        ):
            return view
        if mode == ConfigProtectionMode.ENCRYPTED and not password:
            raise OperationError(Issue.CONFIG_LOCKED)
        if not self.service.protection_available:
            raise OperationError(Issue.VERSION)
        self.backup_revision(binding)
        if mode == ConfigProtectionMode.ENCRYPTED and password is not None:
            return set_password(self.service, binding, password)
        return remove_password(self.service, binding)

    @serialized
    def save(self) -> ConfigView:
        """Rewrite the selected file when the current observation permits writing."""
        binding = self.service.verified_active()
        if not binding.observation.writable:
            raise OperationError(Issue.CONFIG_ACCESS)
        command(self.service.context(binding), ("config", "touch"), self.cancel)
        return self.service.reload()

    @quiescent
    def import_copy(
        self,
        source: ConfigBinding,
        mode: ConfigProtectionMode,
        password: str | None = None,
    ) -> ConfigView:
        self.service.check_cancelled()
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
        with self.commit.prepare(source, destination, mode, password, "import") as (
            prepared,
            definitions,
        ):
            return self.commit.commit(prepared, definitions)

    @quiescent
    def create(
        self,
        destination: Path | None,
        source: ConfigSourceMode,
        mode: ConfigProtectionMode,
        password: str | None = None,
        cwd: Path | None = None,
    ) -> ConfigView:
        self.service.check_cancelled()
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
            with self.commit.prepare(
                binding, destination, mode, password, "create"
            ) as (prepared, definitions):
                prepared = replace(
                    prepared,
                    after=replace(
                        prepared.after,
                        source=source,
                        location_context=binding.location_context,
                    ),
                )
                view = self.commit.commit(prepared, definitions)
        finally:
            if view is None:
                try:
                    dispose_empty_rclone_backups(seed)
                    dispose_leaf(seed)
                finally:
                    release(self.repository.directory, seed)
            else:
                cleanup_failed = cleanup_committed(
                    self.repository.directory, seed, rclone_seed=True
                )
        return replace(view, cleanup_failed=view.cleanup_failed or cleanup_failed)

    @serialized
    def export(
        self, destination: Path, mode: ConfigProtectionMode, password: str | None = None
    ) -> ConfigView:
        binding = self.service.verified_active()
        with self.commit.prepare(binding, destination, mode, password, "export") as (
            prepared,
            definitions,
        ):
            return self.commit.commit(prepared, definitions)

    @quiescent
    def restore(
        self,
        source: ConfigBinding,
        mode: ConfigProtectionMode | None = None,
        password: str | None = None,
    ) -> ConfigView:
        binding = self.service.verified_active()
        current_backup = self.backup_revision(binding, preserve=Path(source.path))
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
        with self.commit.prepare(
            source,
            Path(binding.path),
            mode or source.observation.protection,
            password,
            "restore",
        ) as (prepared, definitions):
            prepared = replace(
                prepared,
                expected_hash=current_backup.sha256,
                after=replace(
                    prepared.after,
                    source=binding.source,
                    cwd=binding.cwd,
                    location_context=binding.location_context,
                ),
            )
            return self.commit.commit(prepared, definitions)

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
        return replace(
            backup.binding, path=str(path), observation=observe_backup(backup)
        )

    @serialized
    def delete_backup(self, backup: ConfigBackup) -> None:
        self.service.check_cancelled()
        self.repository.delete_backup(backup)

    @serialized
    def retire_reference(self, reference: CredentialReference) -> None:
        """Exclude source adoption while checking and deleting an unused generation."""
        with config_lease(reference.config_id):
            self.service.check_cancelled()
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

    @quiescent
    def recover_backup(
        self,
        backup: ConfigBackup,
        mode: ConfigProtectionMode | None = None,
        password: str | None = None,
    ) -> ConfigView:
        """Explicit replacement of unresolved bytes after a fresh exact comparison.

        Preserve the current bytes as a restricted recovery artifact. Commit
        only if the destination still matches the state observed for recovery.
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
        with self.commit.prepare(
            source,
            Path(active.path),
            mode or source.observation.protection,
            password,
            "restore_missing" if missing else "restore",
        ) as (prepared, definitions):
            prepared = replace(
                prepared,
                expected_hash=digest(data),
                after=replace(
                    prepared.after,
                    source=active.source,
                    cwd=active.cwd,
                    location_context=active.location_context,
                ),
            )
            return self.commit.commit(prepared, definitions)
