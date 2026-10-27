"""Explicit side-by-side maintenance; no updater overwrites an external binary."""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from btclone.application.configurations import ConfigBindingService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigSourceMode
from btclone.domain.installation import Dependency, InstallRecord, Offer, ProgressSink
from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_locator import ConfigLocator
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.dependency_installer import DependencyInstaller
from btclone.infrastructure.executable_lease import executable_lease
from btclone.infrastructure.maintenance_store import MaintenanceRecord, MaintenanceStore
from btclone.infrastructure.process import run_probe


@dataclass(frozen=True)
class MaintenanceOffer:
    previous: InstallRecord
    selected: Assessment
    offer: Offer


class DependencyMaintenance:
    """Worker-only; recovery changes selection, never rolls back cloud/config data.

    Interrupted installs retain the existing installation journal. A verified
    side-by-side copy remains available after failures; nothing removes an old
    executable, external driver, cache, credential or configuration.
    """

    def __init__(
        self,
        backend: DependencyInstaller,
        preferences: PreferencesService,
        configurations: ConfigBindingService,
    ) -> None:
        self.backend, self.preferences, self.configurations = (
            backend,
            preferences,
            configurations,
        )
        self.store = MaintenanceStore(configurations.repository.directory)

    def review(self) -> MaintenanceOffer:
        self.configurations.require_quiescent()
        selected = self.preferences.settings.selected
        if selected is None:
            raise OperationError(Issue.MISSING)
        previous = next(
            (
                r
                for r in self.backend.store.records()
                if r.dependency == Dependency.RCLONE and r.path == selected.path
            ),
            None,
        )
        if (
            previous is None
            or previous.ownership != "app_assisted"
            or re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", previous.version)
            is None
            or Path(previous.path)
            != self.backend.files.destination(previous.version) / "rclone.exe"
        ):
            raise OperationError(Issue.ALREADY_INSTALLED)
        offer = self.backend.offer(Dependency.RCLONE)
        if tuple(map(int, offer.artifact.version.split("."))) <= tuple(
            map(int, previous.version.split("."))
        ):
            raise OperationError(Issue.ALREADY_INSTALLED)
        actual = self.backend.probe.rclone(selected.path)
        if actual.state != State.READY or (actual.sha256, actual.version) != (
            selected.sha256,
            previous.version,
        ):
            raise OperationError(Issue.CHANGED)
        pending = self.store.load()
        if pending and pending.stage in {"prepared", "installed"}:
            raise OperationError(Issue.OUTCOME_UNKNOWN)
        return MaintenanceOffer(previous, selected, offer)

    def update(self, consented: MaintenanceOffer, progress: ProgressSink) -> Assessment:
        if self.review() != consented:
            raise OperationError(Issue.CHANGED)
        record = MaintenanceRecord(consented.selected)
        self.store.save(record)
        with executable_lease(
            Path(consented.selected.path),
            consented.selected.sha256,
            self.backend.cancel,
        ):
            result = self.backend.install(
                consented.offer, progress, previous=consented.previous
            )
        record = replace(record, after=result.assessment, stage="installed")
        self.store.save(record)
        self.select(result.assessment)
        self.store.save(replace(record, stage="switched"))
        return result.assessment

    def compatible(self, assessment: Assessment) -> None:
        """Real API/config reads, no mount, transfer or credential mutation."""
        configs = self.configurations
        binding = configs.verified_active()
        path, cancel = Path(assessment.path), self.backend.cancel
        with executable_lease(path, assessment.sha256, cancel):
            for arguments, required, limit in (
                (("mount", "--help"), b"--vfs-cache-mode", 131072),
                (("help", "flags", "rc"), b"--rc-htpasswd", 65536),
                (("copy", "--help"), b"--ignore-existing", 131072),
            ):
                if required not in run_probe(
                    path, arguments, cancel, output_limit=limit
                ):
                    raise OperationError(Issue.VERSION)
            if (
                binding.source == ConfigSourceMode.RCLONE_DEFAULT
                and str(
                    ConfigLocator(path, Path(binding.cwd), cancel).discover()
                ).casefold()
                != binding.path.casefold()
            ):
                raise OperationError(Issue.CONFIG_CONFLICT)
            context = replace(
                configs.context(binding),
                executable=assessment.path,
                executable_hash=assessment.sha256,
            )
            with ConfigController(
                context, configs.repository.directory / "runtime", cancel
            ).running() as rc:
                rc.definitions()
            if observe(Path(binding.path)) != binding.observation:
                raise OperationError(Issue.CONFIG_CONFLICT)

    def select(self, assessment: Assessment) -> None:
        self.configurations.require_quiescent()
        self.compatible(assessment)
        previous = self.preferences.settings.selected
        with executable_lease(
            Path(assessment.path), assessment.sha256, self.backend.cancel
        ):
            actual = self.preferences.select(assessment.path)
        if actual.sha256 != assessment.sha256:
            # select has already persisted. Restore only the exact original
            # settings snapshot; never follow a replaced rollback executable.
            self.preferences.settings = self.preferences.store.save(
                replace(self.preferences.settings, selected=previous)
            )
            raise OperationError(Issue.CHANGED)
        self.configurations.executable = actual
        self.configurations.protection_available = False

    def rollback(self, *, confirmed: bool = False) -> Assessment:
        if not confirmed:
            raise OperationError(Issue.CANCELLED)
        record = self.store.load()
        if record is None:
            raise OperationError(Issue.MISSING)
        if (
            Path(record.before.path)
            != self.backend.files.destination(record.before.version) / "rclone.exe"
        ):
            raise OperationError(Issue.CHANGED)
        selected = self.preferences.settings.selected
        if selected is None or selected.path not in {
            record.before.path,
            record.after.path if record.after else record.before.path,
        }:
            raise OperationError(Issue.CHANGED)
        self.select(record.before)
        self.store.save(replace(record, stage="rolled_back"))
        return record.before
