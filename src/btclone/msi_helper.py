"""Unelevated owned child: bound UAC waiting without terminating Windows Installer."""

import threading
import uuid
from dataclasses import replace
from pathlib import Path

from btclone.domain.installation import Dependency, Stage
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.helper_output import write_result
from btclone.infrastructure.installation_store import InstallationStore
from btclone.infrastructure.installer_trust import verify_hash
from btclone.infrastructure.manifest import approved_artifacts
from btclone.infrastructure.msi import launch_msi, shell_apartment
from btclone.infrastructure.owned_files import held_file


def main(directory: str, identifier: str) -> int:
    try:
        if str(uuid.UUID(identifier)) != identifier:
            raise OperationError(Issue.INSTALLER)
        state = Path(directory)
        store = InstallationStore(state)
        run = next(item for item in store.runs() if item.id == identifier)
        expected = state / "dependency-staging" / identifier
        if (
            run.dependency != Dependency.WINFSP
            or run.stage != Stage.INSTALLING
            or Path(run.directory) != expected
            or not run.boot
            or run.pid
        ):
            raise OperationError(Issue.INSTALLER)
        cancel = threading.Event()
        artifact = approved_artifacts()[Dependency.WINFSP]
        path = expected / "artifact.bin"

        def started(pid: int, created: str) -> None:
            if not pid or not created:
                raise OperationError(Issue.OUTCOME_UNKNOWN)
            store.save_run(replace(run, pid=pid, process_created=created))

        # Parent holds the same file through signature validation and this
        # entire launch. This second hash rejects a detached/replayed helper.
        with held_file(path), shell_apartment():
            verify_hash(artifact, path, cancel)
            code = launch_msi(path, started, cancel, lambda: None)
        result: dict[str, object] = {"code": code}
    except Exception as exc:
        issue = exc.issue if isinstance(exc, OperationError) else Issue.OUTCOME_UNKNOWN
        result = {"issue": issue.value}
    return write_result(result)


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1], sys.argv[2]))
