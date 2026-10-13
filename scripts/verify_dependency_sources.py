"""Download reviewed fixtures into a fresh private cache; never launch an installer."""

import argparse
import json
import threading
from dataclasses import asdict
from pathlib import Path

from rclone_manager.domain.installation import Dependency, Progress
from rclone_manager.infrastructure.download import Downloader
from rclone_manager.infrastructure.installer_trust import verify_hash, verify_msi
from rclone_manager.infrastructure.manifest import approved_artifacts
from rclone_manager.infrastructure.owned_files import held_directory, held_file
from rclone_manager.infrastructure.paths import prepare_directory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-dir", type=Path, required=True)
    args = parser.parse_args()
    directory = args.download_dir.absolute()
    if directory.exists():
        parser.error("Use a new cache directory; existing evidence is preserved")
    with held_directory(directory.parent):
        prepare_directory(directory)
    cancel = threading.Event()
    evidence = []
    for dependency, artifact in approved_artifacts().items():
        latest: Progress | None = None

        def measured(value: Progress) -> None:
            nonlocal latest
            latest = value

        target = directory / (
            "rclone.zip" if dependency == Dependency.RCLONE else "winfsp.msi"
        )
        with held_directory(directory):
            Downloader(cancel).download(artifact, target, measured)
        with held_file(target):
            verify_hash(artifact, target, cancel)
            if dependency == Dependency.WINFSP:
                verify_msi(artifact, target, cancel)
        evidence.append(
            {
                "dependency": dependency.value,
                "size": target.stat().st_size,
                "sha256": artifact.sha256,
                "measured_progress": asdict(latest) if latest else None,
                "installer_executed": False,
            }
        )
    (directory / "evidence.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf-8"
    )
    print(directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
