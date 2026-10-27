"""Real installation coordinator with immutable consent and durable outcomes."""

import os
import threading
from dataclasses import replace
from pathlib import Path

from btclone.domain.installation import (
    Artifact,
    Dependency,
    InstallationRepository,
    InstallRecord,
    InstallResult,
    InstallRun,
    Offer,
    Progress,
    ProgressSink,
    Stage,
)
from btclone.domain.models import DependencyProbe, Issue, OperationError, State
from btclone.infrastructure.archives import extract_rclone
from btclone.infrastructure.download import Downloader
from btclone.infrastructure.installation_files import InstallationFiles
from btclone.infrastructure.installer_trust import verify_hash, verify_msi
from btclone.infrastructure.manifest import approved_artifacts
from btclone.infrastructure.msi import boot_identity, installer_running
from btclone.infrastructure.msi_process import run_installer
from btclone.infrastructure.owned_files import held_directory, held_file
from btclone.infrastructure.paths import prepare_directory


class DependencyInstaller:
    def __init__(
        self,
        store: InstallationRepository,
        probe: DependencyProbe,
        files: InstallationFiles,
        cancel: threading.Event,
    ) -> None:
        self.store, self.probe, self.files, self.cancel = store, probe, files, cancel
        self.artifacts = approved_artifacts()
        self.downloader = Downloader(cancel)

    def offer(self, dependency: Dependency) -> Offer:
        artifact = self.artifacts[dependency]
        destination = (
            str(self.files.destination(artifact.version) / "rclone.exe")
            if dependency == Dependency.RCLONE
            else "%ProgramFiles(x86)%\\WinFsp (Windows Installer)"
        )
        return Offer(artifact, destination)

    def _preflight(self, offer: Offer, previous: InstallRecord | None = None) -> None:
        if offer != self.offer(offer.artifact.dependency):
            raise OperationError(Issue.HASH)
        if self.store.runs():
            raise OperationError(Issue.OUTCOME_UNKNOWN)
        if offer.artifact.dependency == Dependency.RCLONE:
            if previous is not None:
                if (
                    previous not in self.store.records()
                    or previous.dependency != Dependency.RCLONE
                    or previous.ownership != "app_assisted"
                    or Path(previous.path)
                    != self.files.destination(previous.version) / "rclone.exe"
                    or self.probe.rclone(previous.path).state != State.READY
                    or tuple(map(int, offer.artifact.version.split(".")))
                    <= tuple(map(int, previous.version.split(".")))
                ):
                    raise OperationError(Issue.ALREADY_INSTALLED)
            elif any(
                self.probe.rclone(path).state == State.READY
                for path in self.probe.candidates()
            ):
                raise OperationError(Issue.ALREADY_INSTALLED)
            if Path(offer.destination).parent.exists():
                raise OperationError(Issue.DESTINATION)
        elif previous is not None or self.probe.winfsp().state != State.MISSING:
            # Presence/check failure is not permission to reinstall/upgrade a
            # shared component. Route the user to its owner/manual repair.
            raise OperationError(Issue.ALREADY_INSTALLED)
        self._check_cancel()

    def install(
        self,
        offer: Offer,
        progress: ProgressSink,
        *,
        previous: InstallRecord | None = None,
    ) -> InstallResult:
        self._preflight(offer, previous)
        run = self.files.prepare(offer)
        try:
            self.store.save_run(run)
        except Exception:
            self.files.cleanup(run)
            raise

        def stage(value: Stage) -> None:
            nonlocal run
            run = replace(run, stage=value)
            self.store.save_run(run)
            progress(Progress(run.dependency, value))

        try:
            stage(Stage.DOWNLOADING)
            directory = Path(run.directory)
            partial, artifact_path = (
                directory / "artifact.part",
                directory / "artifact.bin",
            )
            with held_directory(directory):
                self.downloader.download(offer.artifact, partial, progress)
                os.rename(partial, artifact_path)  # Windows refuses existing targets.
            stage(Stage.VERIFYING)
            with held_file(artifact_path):
                verify_hash(offer.artifact, artifact_path, self.cancel)
                if run.dependency == Dependency.RCLONE:
                    result = self._rclone(offer.artifact, artifact_path, run, progress)
                    # _rclone records the commit-intent run before renaming.
                    run = next(item for item in self.store.runs() if item.id == run.id)
                else:
                    verify_msi(offer.artifact, artifact_path, self.cancel)
                    self._check_cancel()
                    if self.probe.winfsp().state != State.MISSING:
                        raise OperationError(Issue.ALREADY_INSTALLED)
                    run = replace(run, boot=boot_identity(self.cancel))
                    stage(Stage.INSTALLING)
                    code = run_installer(directory.parent.parent, run.id, self.cancel)
                    run = next(item for item in self.store.runs() if item.id == run.id)
                    if code == 1602:
                        raise OperationError(Issue.CANCELLED)
                    if code not in (0, 3010):
                        # 1641 would mean an unexpected restart despite /norestart.
                        raise OperationError(
                            Issue.OUTCOME_UNKNOWN if code == 1641 else Issue.INSTALLER
                        )
                    assessment = self.probe.winfsp()
                    if (
                        assessment.state != State.READY
                        or not assessment.version.startswith(
                            offer.artifact.version + "."
                        )
                    ):
                        raise OperationError(Issue.OUTCOME_UNKNOWN)
                    record = InstallRecord(
                        run.dependency,
                        offer.artifact.version,
                        assessment.path,
                        "shared_external",
                        offer.artifact.sha256,
                        run.boot if code == 3010 else "",
                    )
                    result = InstallResult(record, assessment, code == 3010)
            self.files.cleanup(run)
            terminal = (
                Stage.RESTART_REQUIRED if result.restart_required else Stage.READY
            )
            self.store.finish(replace(run, stage=terminal), result.record)
            progress(Progress(run.dependency, terminal))
            return result
        except Exception as exc:
            issue = exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
            # The extraction/launch child may have durably advanced the intent
            # before raising. Never erase that evidence with our older snapshot.
            try:
                run = next(
                    (item for item in self.store.runs() if item.id == run.id), run
                )
            except OperationError:
                raise OperationError(Issue.OUTCOME_UNKNOWN) from exc
            committed = run.dependency == Dependency.RCLONE and bool(
                run.executable_sha256
            )
            launched = (
                run.dependency == Dependency.WINFSP
                and run.stage == Stage.INSTALLING
                and issue not in {Issue.ELEVATION, Issue.INSTALLER, Issue.CANCELLED}
            )
            if issue == Issue.OUTCOME_UNKNOWN or committed or launched:
                self.store.save_run(replace(run, stage=Stage.UNKNOWN))
                progress(Progress(run.dependency, Stage.UNKNOWN))
                issue = Issue.OUTCOME_UNKNOWN
            else:
                try:
                    self.files.cleanup(run)
                except OperationError:
                    self.store.save_run(replace(run, stage=Stage.UNKNOWN))
                    raise OperationError(Issue.CLEANUP) from exc
                terminal = Stage.CANCELLED if issue == Issue.CANCELLED else Stage.FAILED
                self.store.save_run(replace(run, stage=terminal))
                progress(Progress(run.dependency, terminal))
            raise OperationError(issue) from exc

    def _rclone(
        self, artifact: Artifact, archive: Path, run: InstallRun, progress: ProgressSink
    ) -> InstallResult:
        # Distinct routine prevents the MSI path from gaining file-copy authority.
        run = replace(run, stage=Stage.EXTRACTING)
        self.store.save_run(run)
        progress(Progress(run.dependency, Stage.EXTRACTING))
        candidate = Path(run.candidate)
        with held_directory(candidate.parent):
            if candidate.exists():
                raise OperationError(Issue.DESTINATION)
            prepare_directory(candidate)
        with held_directory(candidate):
            extract_rclone(artifact, archive, candidate, self.cancel)
            assessment = self.probe.rclone(str(candidate / "rclone.exe"))
            if (
                assessment.state != State.READY
                or assessment.version != artifact.version
            ):
                raise OperationError(Issue.VERSION)
            self._check_cancel()
        run = replace(run, stage=Stage.INSTALLING, executable_sha256=assessment.sha256)
        self.store.save_run(run)  # durable commit intent before the directory rename
        progress(Progress(run.dependency, Stage.INSTALLING))
        with held_directory(candidate.parent):
            os.rename(candidate, Path(run.destination).parent)
        final = self.probe.rclone(run.destination)
        if final.state != State.READY or final.sha256 != assessment.sha256:
            raise OperationError(Issue.OUTCOME_UNKNOWN)
        record = InstallRecord(
            Dependency.RCLONE,
            artifact.version,
            run.destination,
            "app_assisted",
            artifact.sha256,
        )
        return InstallResult(record, replace(final, ownership="app_assisted"))

    def _check_cancel(self) -> None:
        if self.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    def reconcile(self, progress: ProgressSink) -> None:
        """No repeat installation after an unknown launch/commit outcome."""
        for run in self.store.runs():
            self.files.validate_run(run)
            if run.dependency == Dependency.RCLONE and run.executable_sha256:
                assessment = self.probe.rclone(run.destination)
                if (
                    assessment.state == State.READY
                    and assessment.sha256 == run.executable_sha256
                ):
                    artifact = self.artifacts[run.dependency]
                    if run.destination != self.offer(run.dependency).destination:
                        raise OperationError(Issue.OUTCOME_UNKNOWN)
                    self.files.cleanup(run)
                    self.store.finish(
                        replace(run, stage=Stage.READY),
                        InstallRecord(
                            run.dependency,
                            assessment.version,
                            run.destination,
                            "app_assisted",
                            artifact.sha256,
                        ),
                    )
                    progress(Progress(run.dependency, Stage.READY))
                    continue
            if (
                run.dependency == Dependency.WINFSP
                and run.stage
                in {
                    Stage.INSTALLING,
                    Stage.UNKNOWN,
                }
                and (run.boot or run.pid or run.stage == Stage.INSTALLING)
            ):
                # Missing process identity may mean a crash between UAC/launch
                # and journal update. Only an observed reboot resolves that gap.
                if run.pid and installer_running(run.pid, run.process_created):
                    progress(Progress(run.dependency, Stage.UNKNOWN))
                    continue
                if not run.boot or boot_identity(self.cancel) == run.boot:
                    progress(Progress(run.dependency, Stage.UNKNOWN))
                    continue
                assessment = self.probe.winfsp()
                artifact = self.artifacts[run.dependency]
                if assessment.state == State.READY and assessment.version.startswith(
                    artifact.version + "."
                ):
                    self.files.cleanup(run)
                    self.store.finish(
                        replace(run, stage=Stage.READY),
                        InstallRecord(
                            run.dependency,
                            artifact.version,
                            assessment.path,
                            "shared_external",
                            artifact.sha256,
                        ),
                    )
                    progress(Progress(run.dependency, Stage.READY))
                    continue
                if assessment.state == State.MISSING:
                    # A proven reboot ends all previous installer processes;
                    # confirmed absence permits cleanup, never a silent retry.
                    self.files.cleanup(run)
                    self.store.save_run(replace(run, stage=Stage.FAILED))
                    progress(Progress(run.dependency, Stage.FAILED))
                    continue
            if run.stage not in {Stage.INSTALLING, Stage.UNKNOWN} or (
                not run.boot and not run.executable_sha256 and not run.pid
            ):
                self.files.cleanup(run)
                self.store.save_run(replace(run, stage=Stage.CANCELLED))
                progress(Progress(run.dependency, Stage.CANCELLED))
            else:
                progress(Progress(run.dependency, Stage.UNKNOWN))
        for record in self.store.records():
            if record.dependency == Dependency.WINFSP and record.restart_boot:
                current = boot_identity(self.cancel)
                assessment = self.probe.winfsp()
                stage = Stage.RESTART_REQUIRED
                if current != record.restart_boot and assessment.state == State.READY:
                    stage = Stage.READY
                progress(Progress(record.dependency, stage))
