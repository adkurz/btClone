"""Trust and pipe fault fixtures supplement actual read-only signed MSI checks."""

import ctypes as c
import hashlib
import threading
from ctypes import wintypes as w
from dataclasses import replace
from pathlib import Path

import pytest
from native_faults import library

from rclone_manager.domain.installation import Dependency
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure import helper_output, installer_trust, windows_trust
from rclone_manager.infrastructure.manifest import approved_artifacts


@pytest.mark.integration
def test_actual_signed_and_unsigned_trust_adapter_in_measured_process(
    reviewed_winfsp, tmp_path
):
    signed = windows_trust.verify_signature(reviewed_winfsp)
    artifact = approved_artifacts()[Dependency.WINFSP]
    assert signed == {
        "status": 0,
        "publisher": artifact.publisher,
        "certificate_sha256": artifact.certificate_sha256,
    }
    unsigned = tmp_path / "unsigned.msi"
    unsigned.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + b"unsigned-test-only")
    result = windows_trust.verify_signature(unsigned)
    assert result["status"] != 0
    assert result["publisher"] == result["certificate_sha256"] == ""


@pytest.mark.parametrize(
    "fault",
    [
        "status",
        "provider",
        "signer",
        "certificate",
        "empty_cert",
        "size",
        "name",
        "success",
    ],
)
def test_trust_provider_failures_always_release_verification_state(monkeypatch, fault):
    states = []
    raw = (c.c_ubyte * 4)(1, 2, 3, 4)
    certificate = windows_trust.Certificate(
        1, raw, 65536 if fault == "size" else 4, None, None
    )
    entry = windows_trust.ProviderCertificate(
        c.sizeof(windows_trust.ProviderCertificate),
        None if fault == "empty_cert" else c.pointer(certificate),
    )

    def verify(hwnd, action, pointer):
        data = c.cast(pointer, c.POINTER(windows_trust.TrustData)).contents
        states.append(data.state_action)
        assert data.ui == 2 and data.revocation == 1 and data.flags == 0x80
        return 0x800B0100 if fault == "status" else 0

    def name(context, kind, flags, parameter, buffer, size):
        buffer.value = "Approved test publisher"
        return 0 if fault == "name" else len(buffer.value) + 1

    trust = library(
        WinVerifyTrust=verify,
        WTHelperProvDataFromStateData=lambda *args: None if fault == "provider" else 1,
        WTHelperGetProvSignerFromChain=lambda *args: None if fault == "signer" else 2,
        WTHelperGetProvCertFromChain=lambda *args: (
            None if fault == "certificate" else c.pointer(entry)
        ),
    )
    crypt = library(CertGetNameStringW=name)
    monkeypatch.setattr(
        windows_trust.c,
        "WinDLL",
        lambda name, **kwargs: trust if name == "wintrust" else crypt,
    )
    result = windows_trust.verify_signature(Path("C:/fixture/never-executed.msi"))
    assert states == [1, 2]
    assert (result["status"] == 0) == (fault == "success")
    if fault == "success":
        assert result["certificate_sha256"] == hashlib.sha256(bytes(raw)).hexdigest()
        assert result["publisher"] == "Approved test publisher"


@pytest.mark.parametrize(
    "result", [b"invalid-json", b'{"status":true}', b'{"status":0}', b"[]"]
)
def test_malformed_trust_helper_reply_blocks_execution(tmp_path, monkeypatch, result):
    data = bytes.fromhex("d0cf11e0a1b11ae1") + b"fixture"
    path = tmp_path / "fixture.msi"
    path.write_bytes(data)
    artifact = replace(
        approved_artifacts()[Dependency.WINFSP],
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    monkeypatch.setattr(installer_trust, "run_probe", lambda *args, **kwargs: result)
    with pytest.raises(OperationError) as failure:
        installer_trust.verify_msi(artifact, path, threading.Event())
    assert failure.value.issue == Issue.TRUST_UNAVAILABLE


def test_hash_and_container_fail_before_trust_launch(tmp_path, monkeypatch):
    path = tmp_path / "fixture.msi"
    path.write_bytes(b"not-an-MSI")
    artifact = replace(
        approved_artifacts()[Dependency.WINFSP],
        size=path.stat().st_size,
        sha256="0" * 64,
    )
    monkeypatch.setattr(
        installer_trust,
        "run_probe",
        lambda *args, **kwargs: pytest.fail(
            "Invalid artifact must not launch a helper"
        ),
    )
    with pytest.raises(OperationError) as failure:
        installer_trust.verify_hash(artifact, path, threading.Event())
    assert failure.value.issue == Issue.HASH
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(OperationError) as failure:
        installer_trust.verify_hash(artifact, path, cancel)
    assert failure.value.issue == Issue.CANCELLED
    artifact = replace(artifact, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    with pytest.raises(OperationError) as failure:
        installer_trust.verify_msi(artifact, path, threading.Event())
    assert failure.value.issue == Issue.SIGNATURE


@pytest.mark.parametrize(
    "fault", ["oversize", "failed_write", "short_write", "success"]
)
def test_helper_pipe_output_requires_complete_bounded_write(monkeypatch, fault):
    writes = []

    def write(handle, pointer, size, count, overlapped):
        writes.append(c.string_at(pointer, size))
        c.cast(count, c.POINTER(w.DWORD)).contents.value = size - (
            fault == "short_write"
        )
        return fault != "failed_write"

    kernel = library(GetStdHandle=lambda *args: 1, WriteFile=write)
    monkeypatch.setattr(helper_output.c, "WinDLL", lambda *args, **kwargs: kernel)
    result = helper_output.write_result(
        {"issue": "x" * 2048} if fault == "oversize" else {"code": 0}
    )
    assert result == (0 if fault == "success" else 1)
    assert bool(writes) == (fault != "oversize")
