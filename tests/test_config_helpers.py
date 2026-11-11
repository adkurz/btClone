"""Real private Win32 pipes exercise helper delivery without console disclosure."""

import ctypes
import json
from ctypes import wintypes
from dataclasses import replace
from uuid import uuid4

import pytest
import pywintypes
import win32file
import win32pipe

from btclone import config_verification, password_helper
from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
)
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.uninstall_inventory import configuration_inventory


def pipe_result(operation):
    """Replace only native stdout during a synchronous call, always restoring it."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
    kernel.SetStdHandle.restype = wintypes.BOOL
    reader, writer = win32pipe.CreatePipe(None, 0)
    original = kernel.GetStdHandle(0xFFFFFFF5)
    writer_closed = False
    try:
        assert kernel.SetStdHandle(0xFFFFFFF5, int(writer))
        try:
            result = operation()
        finally:
            assert kernel.SetStdHandle(0xFFFFFFF5, original)
            writer.Close()
            writer_closed = True
        try:
            _, output = win32file.ReadFile(reader, 4096)
        except pywintypes.error as exc:
            assert exc.winerror == 109
            output = b""
        return result, output
    finally:
        reader.Close()
        if not writer_closed:
            writer.Close()


def test_retired_webdav_schema_remains_readable(workspace, monkeypatch):
    repository = ConfigRepository(workspace)
    reference = CredentialReference.new(str(uuid4()), f"btClone-test-{uuid4()}")
    repository.retain_reference(reference)
    with repository.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        db.execute(
            "CREATE TABLE webdav_command_trust (config_id TEXT NOT NULL, "
            "remote_id TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(config_id,remote_id))"
        )
        row = (reference.config_id, str(uuid4()), "a" * 64)
        db.execute("INSERT INTO webdav_command_trust VALUES (?, ?, ?)", row)
        db.execute("PRAGMA user_version=3")

    reopened = ConfigRepository(workspace)
    assert reopened.references() == (reference,)
    assert configuration_inventory(workspace, reference.namespace) == (
        set(),
        {reference},
    )
    monkeypatch.delenv("RCLONE_PASSWORD_CHANGE", raising=False)

    def retrieve(store, selected):
        assert selected == reference
        return "fixture-password"

    monkeypatch.setattr(WindowsCredentialStore, "retrieve", retrieve)
    arguments = [
        reference.config_id,
        reference.config_id,
        reference.generation,
        "none",
        reference.namespace,
        str(workspace),
    ]
    assert pipe_result(lambda: password_helper.main(arguments)) == (
        0,
        b"fixture-password\n",
    )
    with reopened.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (3,)
        assert db.execute("SELECT * FROM webdav_command_trust").fetchone() == row


@pytest.mark.integration
def test_helper_delivers_only_registered_generation_to_private_pipe(
    configs, monkeypatch
):
    service, root = configs
    old = CredentialReference.new(str(uuid4()), service.namespace)
    new = CredentialReference.new(str(uuid4()), service.namespace)
    for reference, secret in ((old, "Old-ä-fixture!"), (new, "New-ü-fixture!")):
        service.repository.retain_reference(reference)
        service.secrets.store(reference, secret)
    arguments = [
        old.config_id,
        new.config_id,
        old.generation,
        new.generation,
        old.namespace,
        str(service.repository.directory),
    ]
    monkeypatch.delenv("RCLONE_PASSWORD_CHANGE", raising=False)
    assert pipe_result(lambda: password_helper.main(arguments)) == (
        0,
        "Old-ä-fixture!\n".encode(),
    )
    monkeypatch.setenv("RCLONE_PASSWORD_CHANGE", "1")
    assert pipe_result(lambda: password_helper.main(arguments)) == (
        0,
        "New-ü-fixture!\n".encode(),
    )
    service.secrets.delete(new)
    assert pipe_result(lambda: password_helper.main(arguments)) == (1, b"")
    for invalid in (
        [],
        arguments[:4],
        [
            old.config_id,
            new.config_id,
            "none",
            "none",
            old.namespace,
            str(service.repository.directory),
        ],
        [
            old.config_id,
            new.config_id,
            old.generation,
            new.generation,
            old.namespace,
            "relative",
        ],
    ):
        assert pipe_result(lambda values=invalid: password_helper.main(values)) == (
            1,
            b"",
        )


@pytest.mark.integration
def test_helper_refuses_file_stdout_even_with_valid_registered_secret(configs):
    service, root = configs
    reference = CredentialReference.new(str(uuid4()), service.namespace)
    service.repository.retain_reference(reference)
    service.secrets.store(reference, "Fixture-must-not-reach-file!")
    path = root / "stdout.txt"
    handle = win32file.CreateFile(
        str(path), win32file.GENERIC_WRITE, 0, None, win32file.CREATE_NEW, 0, None
    )
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes, kernel.GetStdHandle.restype = (
        [wintypes.DWORD],
        wintypes.HANDLE,
    )
    kernel.SetStdHandle.argtypes, kernel.SetStdHandle.restype = (
        [wintypes.DWORD, wintypes.HANDLE],
        wintypes.BOOL,
    )
    original = kernel.GetStdHandle(0xFFFFFFF5)
    try:
        assert kernel.SetStdHandle(0xFFFFFFF5, int(handle))
        assert (
            password_helper.main(
                [
                    reference.config_id,
                    reference.config_id,
                    reference.generation,
                    "none",
                    reference.namespace,
                    str(service.repository.directory),
                ]
            )
            == 1
        )
    finally:
        assert kernel.SetStdHandle(0xFFFFFFF5, original)
        handle.Close()
    assert path.read_bytes() == b""


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("remote_metadata", [False, True])
def test_no_gui_probe_reports_real_readiness_and_sanitized_failure(
    configs, mode, remote_metadata
):
    service, root = configs
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Fixture-probe-secret!" if mode == ConfigProtectionMode.ENCRYPTED else None,
    )
    store = SqliteSettings(service.repository.directory)
    settings = store.load()
    store.save(replace(settings, selected=service.executable))
    code, data = pipe_result(
        lambda: config_verification.main(
            str(service.repository.directory), remote_metadata
        )
    )
    assert code == 0
    assert json.loads(data)["state"] == "ready"
    assert json.loads(data)["protection"] == mode.value
    if remote_metadata:
        assert (
            json.loads(data)["provider_count"] >= 60
            and json.loads(data)["remote_count"] == 0
        )
    assert b"Fixture-probe-secret!" not in data
    code, data = pipe_result(lambda: config_verification.main("relative"))
    assert code == 1 and json.loads(data)["issue"] == "state_storage"
    assert "relative" not in data.decode()
