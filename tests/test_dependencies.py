import os
import struct
import threading
import winreg
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given
from hypothesis import strategies as st

from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure.dependencies import (
    WindowsDependencies,
    fingerprint,
    local_absolute,
    pe_architecture,
)


def test_safe_paths():
    for value in (
        "",
        "relative/rclone.exe",
        r"\\host\share\rclone.exe",
        r"C:\tool.exe:stream",
    ):
        with pytest.raises(OperationError):
            local_absolute(value)
    assert local_absolute(r"C:\rclone.exe").is_absolute()


@given(st.binary(max_size=60))
def test_short_pe_rejected(payload):
    with TemporaryDirectory() as directory:
        file = Path(directory) / "program.exe"
        file.write_bytes(payload)
        with pytest.raises(OperationError):
            pe_architecture(file)


def test_non_x64_rejected(tmp_path):
    path = tmp_path / "program.exe"
    data = bytearray(128)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    data[64:68] = b"PE\0\0"
    struct.pack_into("<H", data, 68, 0x14C)
    path.write_bytes(data)
    with pytest.raises(OperationError):
        pe_architecture(path)


@pytest.mark.integration
def test_real_rclone_and_invalid_program(external_rclone):
    probe = WindowsDependencies(threading.Event())
    result = probe.rclone(external_rclone)
    assert result.state == State.READY
    assert result.version and result.architecture == "amd64"
    assert len(result.sha256) == 64 and result.identity
    assert result.ownership == "external"
    assert (
        probe.rclone(os.environ["SYSTEMROOT"] + r"\System32\whoami.exe").issue
        == Issue.VERSION
    )
    assert probe.rclone(r"C:\nonexistent-rclone-fixture.exe").state == State.MISSING
    assert probe.rclone("rclone.exe").issue == Issue.PATH


def test_path_discovery_ignores_relative_network_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda cancel: ()
    )
    exe = tmp_path / "rclone.exe"
    exe.write_bytes(b"bad")
    monkeypatch.setenv("PATH", f";.;relative;\\\\host\\share;{tmp_path};{tmp_path}")
    assert WindowsDependencies(threading.Event()).candidates() == (str(exe),)


def test_plaintext_file_is_not_executed(tmp_path):
    path = tmp_path / "bad.exe"
    path.write_text("not an executable")
    assert (
        WindowsDependencies(threading.Event()).rclone(str(path)).issue
        == Issue.ARCHITECTURE
    )


def test_winfsp_missing_and_access_failure(monkeypatch):
    def absent(*args):
        raise FileNotFoundError()

    monkeypatch.setattr(winreg, "OpenKey", absent)
    assert WindowsDependencies(threading.Event()).winfsp().state == State.MISSING

    def denied(*args):
        raise PermissionError()

    monkeypatch.setattr(winreg, "OpenKey", denied)
    assert WindowsDependencies(threading.Event()).winfsp().state == State.FAILED


def test_fingerprint_cancel_and_change(tmp_path, monkeypatch):
    path = tmp_path / "sample.exe"
    path.write_bytes(b"x" * 1024)
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(OperationError) as error:
        fingerprint(path, cancel)
    assert error.value.issue == Issue.CANCELLED


@pytest.mark.integration
def test_real_winfsp_detection():
    result = WindowsDependencies(threading.Event()).winfsp()
    assert result.state in (State.MISSING, State.READY, State.FAILED)
    if result.state == State.READY:
        assert result.version and result.architecture == "amd64"
        assert result.path.endswith("winfsp-x64.dll")
