"""Signature policy fixtures and real read-only WinTrust integration; no MSI launch."""

import hashlib
import json
import threading
from dataclasses import replace

import pytest

from rclone_manager.domain.installation import Dependency
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.installer_trust import verify_msi
from rclone_manager.infrastructure.manifest import approved_artifacts
from rclone_manager.infrastructure.msi import boot_identity, installer_running
from rclone_manager.infrastructure.msi_process import run_installer
from rclone_manager.infrastructure.owned_files import held_file


@pytest.mark.parametrize(
    "status,publisher,cert,issue",
    [
        (0, "wrong", "approved", Issue.SIGNATURE),
        (0, "approved", "wrong", Issue.SIGNATURE),
        (0x800B0100, "approved", "approved", Issue.SIGNATURE),
        (0x80092013, "", "", Issue.TRUST_UNAVAILABLE),
        (-1, "", "", Issue.TRUST_UNAVAILABLE),
    ],
)
def test_bad_signature_publisher_certificate_or_offline_trust_blocks(
    tmp_path, monkeypatch, status, publisher, cert, issue
):
    path = tmp_path / "test.msi"
    data = bytes.fromhex("d0cf11e0a1b11ae1") + b"fixture"
    path.write_bytes(data)
    artifact = replace(
        approved_artifacts()[Dependency.WINFSP],
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
        publisher="approved",
        certificate_sha256="approved",
    )
    monkeypatch.setattr(
        "rclone_manager.infrastructure.installer_trust.run_probe",
        lambda *args, **kwargs: json.dumps(
            {"status": status, "publisher": publisher, "certificate_sha256": cert}
        ).encode(),
    )
    with pytest.raises(OperationError) as failure:
        verify_msi(artifact, path, threading.Event())
    assert failure.value.issue == issue


def test_bad_hash_never_calls_windows_trust(tmp_path, monkeypatch):
    path = tmp_path / "test.msi"
    path.write_bytes(b"untrusted")
    monkeypatch.setattr(
        "rclone_manager.infrastructure.installer_trust.run_probe",
        lambda *args, **kwargs: pytest.fail("Wrong bytes must not reach helper"),
    )
    with pytest.raises(OperationError) as failure:
        verify_msi(approved_artifacts()[Dependency.WINFSP], path, threading.Event())
    assert failure.value.issue == Issue.HASH


@pytest.mark.parametrize(
    "issue,expected",
    [
        (Issue.CANCELLED, Issue.OUTCOME_UNKNOWN),
        (Issue.TIMEOUT, Issue.OUTCOME_UNKNOWN),
        (Issue.ELEVATION, Issue.ELEVATION),
        (Issue.INSTALLER, Issue.INSTALLER),
    ],
)
def test_owned_launch_helper_cancellation_cannot_claim_msi_cancel(
    monkeypatch, tmp_path, issue, expected
):
    def run(*args, **kwargs):
        if issue in {Issue.ELEVATION, Issue.INSTALLER}:
            return json.dumps({"issue": issue.value}).encode()
        raise OperationError(issue)

    monkeypatch.setattr("rclone_manager.infrastructure.msi_process.run_probe", run)
    with pytest.raises(OperationError) as failure:
        run_installer(tmp_path, "test-only", threading.Event())
    assert failure.value.issue == expected


@pytest.mark.integration
def test_official_msi_windows_trust_readonly(reviewed_winfsp):
    path = reviewed_winfsp
    with held_file(path):
        verify_msi(approved_artifacts()[Dependency.WINFSP], path, threading.Event())


@pytest.mark.integration
def test_real_unsigned_artifact_is_rejected(tmp_path):
    path = tmp_path / "unsigned.msi"
    data = bytes.fromhex("d0cf11e0a1b11ae1") + b"unsigned-test-only"
    path.write_bytes(data)
    artifact = replace(
        approved_artifacts()[Dependency.WINFSP],
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    with pytest.raises(OperationError) as failure:
        verify_msi(artifact, path, threading.Event())
    assert failure.value.issue == Issue.SIGNATURE


@pytest.mark.integration
def test_boot_observation_stable_and_no_arbitrary_process_control():
    cancel = threading.Event()
    assert boot_identity(cancel) == boot_identity(cancel)
    assert installer_running(0xFFFFFFFE, "missing-test-process") is False
