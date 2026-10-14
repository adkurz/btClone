"""Fixed owned staging names and recoverable, non-overwriting program commits."""

import uuid
from pathlib import Path

from btclone.domain.installation import Dependency, InstallRun, Offer
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.owned_files import dispose_leaf, held_directory
from btclone.infrastructure.paths import (
    application_directory,
    prepare_directory,
    state_directory,
)

PAYLOAD_FILES = {"rclone.exe", "README.txt", "README.html", "rclone.1", "git-log.txt"}


class InstallationFiles:
    def __init__(self, state: Path, program_root: Path | None = None) -> None:
        self.staging = state / "dependency-staging"
        self.program_root = program_root or application_directory(
            state_directory().parent / "Programs", suffix="Dependencies"
        )

    def destination(self, version: str) -> Path:
        return self.program_root / "rclone" / version

    def prepare(self, offer: Offer) -> InstallRun:
        from btclone.domain.installation import Stage

        self._create(self.staging)
        identifier = str(uuid.uuid4())
        stage = self.staging / identifier
        candidate = ""
        if offer.artifact.dependency == Dependency.RCLONE:
            self._create(self.program_root / "rclone")
            destination = Path(offer.destination).parent
            if (
                destination != self.destination(offer.artifact.version)
                or destination.exists()
            ):
                raise OperationError(Issue.DESTINATION)
            candidate = str(destination.parent / f".{identifier}.incomplete")
        with held_directory(self.staging):
            prepare_directory(stage)
        return InstallRun(
            identifier,
            offer.artifact.dependency,
            Stage.CHECKING,
            str(stage),
            offer.destination,
            candidate=candidate,
        )

    def _create(self, path: Path) -> None:
        local_absolute(str(path))
        missing: list[Path] = []
        current = path
        while not current.exists():
            if current.parent == current:
                raise OperationError(Issue.DESTINATION)
            missing.append(current)
            current = current.parent
        for leaf in reversed(missing):
            with held_directory(leaf.parent):
                prepare_directory(leaf)
        # Existing application-owned roots must also pass the private policy.
        prepare_directory(path)

    def validate_run(self, run: InstallRun) -> None:
        try:
            identifier = str(uuid.UUID(run.id))
        except ValueError as exc:
            raise OperationError(Issue.CLEANUP) from exc
        if str(self.staging / identifier) != run.directory:
            raise OperationError(Issue.CLEANUP)
        if run.candidate:
            expected = self.program_root / "rclone" / f".{identifier}.incomplete"
            if Path(run.candidate) != expected:
                raise OperationError(Issue.CLEANUP)

    def cleanup(self, run: InstallRun) -> None:
        """Delete only fixed filenames in this run's exact UUID directories.

        An unknown file/link/hardlink stops cleanup and preserves the evidence.
        Never remove the committed destination or an external installation.
        """
        self.validate_run(run)
        locations = [(Path(run.directory), {"artifact.part", "artifact.bin"})]
        if run.candidate:
            locations.append((Path(run.candidate), PAYLOAD_FILES))
        for directory, allowed in locations:
            if not directory.exists():
                continue
            with held_directory(directory):
                children = tuple(directory.iterdir())
                if any(child.name not in allowed for child in children):
                    raise OperationError(Issue.CLEANUP)
                for child in children:
                    dispose_leaf(child)
            dispose_leaf(directory, directory=True)
