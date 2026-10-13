"""Hash, MSI format, Windows trust and exact publisher/certificate policy."""

import hashlib
import json
import sys
import threading
from pathlib import Path

from rclone_manager.domain.installation import Artifact
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.process import run_probe


def verify_hash(artifact: Artifact, path: Path, cancel: threading.Event) -> None:
    if path.stat().st_size != artifact.size:
        raise OperationError(Issue.HASH)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(65536):
            if cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            digest.update(chunk)
    if digest.hexdigest() != artifact.sha256:
        raise OperationError(Issue.HASH)


def verify_msi(artifact: Artifact, path: Path, cancel: threading.Event) -> None:
    verify_hash(artifact, path, cancel)
    with path.open("rb") as stream:
        if stream.read(8) != bytes.fromhex("d0cf11e0a1b11ae1"):
            raise OperationError(Issue.SIGNATURE)
    arguments = (
        ("--verify-installer", str(path))
        if getattr(sys, "frozen", False)
        else (
            "-m",
            "rclone_manager.trust_helper",
            str(path),
        )
    )
    try:
        raw = run_probe(
            Path(sys.executable), arguments, cancel, timeout=30, output_limit=2048
        )
        result = json.loads(raw)
        status = result["status"]
        if type(status) is not int:
            raise OperationError(Issue.TRUST_UNAVAILABLE)
        if status in (-1, 0x80092013, 0x800B010E):
            raise OperationError(Issue.TRUST_UNAVAILABLE)
        if (
            status != 0
            or result["publisher"] != artifact.publisher
            or result["certificate_sha256"] != artifact.certificate_sha256
        ):
            raise OperationError(Issue.SIGNATURE)
    except OperationError:
        raise
    except (ValueError, TypeError, KeyError) as exc:
        raise OperationError(Issue.TRUST_UNAVAILABLE) from exc
