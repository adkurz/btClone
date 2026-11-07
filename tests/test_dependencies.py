import os
import struct
import threading
import winreg
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure import dependencies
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
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.current_search_path",
        lambda: f";.;relative;\\\\host\\share;{tmp_path};{tmp_path}",
    )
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


def test_windows_path_is_refreshed_without_inheriting_process_path(
    monkeypatch, tmp_path
):
    old = tmp_path / "old"
    new = tmp_path / "new ä"
    for directory in (old, new):
        directory.mkdir()
        (directory / "rclone.exe").write_bytes(b"test-only")
    monkeypatch.setenv("PATH", str(old))
    token = MagicMock()
    open_token = Mock(return_value=token)
    create_environment = Mock(
        side_effect=[{"Path": str(new)}, {"PATH": str(old)}, {}, {"Path": ""}]
    )
    monkeypatch.setattr(dependencies.win32security, "OpenProcessToken", open_token)
    monkeypatch.setattr(
        dependencies.win32profile, "CreateEnvironmentBlock", create_environment
    )
    monkeypatch.setattr(dependencies, "rclone_locations", lambda _: ())
    probe = WindowsDependencies(threading.Event())
    assert probe.candidates() == (str(new / "rclone.exe"),)
    assert probe.candidates() == (str(old / "rclone.exe"),)
    assert probe.candidates() == ()
    assert probe.candidates() == ()
    assert os.environ["PATH"] == str(old)
    assert create_environment.call_count == token.Close.call_count == 4
    for call in create_environment.call_args_list:
        assert call.args == (int(token), False)
    assert open_token.call_args.args[1] == (
        dependencies.win32con.TOKEN_QUERY | dependencies.win32con.TOKEN_DUPLICATE
    )


@pytest.mark.parametrize("failed_api", ["token", "environment"])
def test_windows_path_read_failure_is_reported_without_stale_fallback(
    monkeypatch, tmp_path, failed_api
):
    (tmp_path / "rclone.exe").write_bytes(b"test-only")
    monkeypatch.setenv("PATH", str(tmp_path))
    token = MagicMock()
    error = dependencies.win32api.error(5, "test-only", "access denied")
    open_token = Mock(return_value=token)
    environment = Mock()
    if failed_api == "token":
        open_token.side_effect = error
    else:
        environment.side_effect = error
    monkeypatch.setattr(dependencies.win32security, "OpenProcessToken", open_token)
    monkeypatch.setattr(
        dependencies.win32profile, "CreateEnvironmentBlock", environment
    )
    with pytest.raises(OperationError) as caught:
        WindowsDependencies(threading.Event()).candidates()
    assert caught.value.issue == Issue.CHECK_FAILED
    assert caught.value.__cause__ is error
    assert token.Close.call_count == (failed_api == "environment")
    if failed_api == "token":
        environment.assert_not_called()


def test_cancelled_discovery_does_not_read_windows_environment(monkeypatch):
    read_path = Mock(
        side_effect=AssertionError("cancelled discovery must not read PATH")
    )
    monkeypatch.setattr(dependencies, "current_search_path", read_path)
    cancel = threading.Event()
    cancel.set()
    assert WindowsDependencies(cancel).candidates() == ()
    read_path.assert_not_called()
