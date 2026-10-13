"""No-GUI helper dispatch and installer intent are validated before execution."""

import ctypes as c
from contextlib import nullcontext
from ctypes import wintypes as w
from dataclasses import replace
from pathlib import Path

import pytest
from native_faults import library

from rclone_manager import main, msi_helper, trust_helper
from rclone_manager.domain.installation import Dependency, Offer, Stage
from rclone_manager.domain.models import Issue
from rclone_manager.infrastructure.installation_files import InstallationFiles
from rclone_manager.infrastructure.installation_store import InstallationStore
from rclone_manager.infrastructure.manifest import approved_artifacts


@pytest.mark.parametrize("fault", ["verify", "write", "short", "success"])
def test_trust_helper_redacted_failure_and_complete_pipe_delivery(monkeypatch, fault):
    writes = []

    def verify(path):
        if fault == "verify":
            raise RuntimeError("private diagnostic must not escape")
        return {
            "status": 0,
            "publisher": "test publisher",
            "certificate_sha256": "approved",
        }

    def write(handle, pointer, size, count, overlapped):
        writes.append(c.string_at(pointer, size))
        c.cast(count, c.POINTER(w.DWORD)).contents.value = size - (fault == "short")
        return fault != "write"

    kernel = library(GetStdHandle=lambda *args: 1, WriteFile=write)
    monkeypatch.setattr(trust_helper, "verify_signature", verify)
    monkeypatch.setattr(trust_helper.ctypes, "WinDLL", lambda *args, **kwargs: kernel)
    assert trust_helper.main("C:/fixture.msi") == (
        1 if fault in {"write", "short"} else 0
    )
    assert b"private" not in writes[0]
    if fault == "verify":
        assert b'"status": -1' in writes[0]


@pytest.mark.parametrize(
    "fault",
    ["invalid_id", "wrong_stage", "bad_hash", "missing_process_identity", "success"],
)
def test_msi_helper_requires_exact_durable_launch_intent(workspace, monkeypatch, fault):
    store = InstallationStore(workspace)
    files = InstallationFiles(workspace, workspace / "programs")
    run = files.prepare(
        Offer(approved_artifacts()[Dependency.WINFSP], "Windows Installer")
    )
    run = replace(
        run,
        stage=Stage.CHECKING if fault == "wrong_stage" else Stage.INSTALLING,
        boot="observed-test-boot",
    )
    store.save_run(run)
    artifact = Path(run.directory) / "artifact.bin"
    artifact.write_bytes(b"fixture-not-an-installer")
    results, launched = [], []
    monkeypatch.setattr(
        msi_helper, "write_result", lambda result: results.append(result) or 0
    )
    monkeypatch.setattr(msi_helper, "shell_apartment", lambda: nullcontext())
    if fault != "bad_hash":
        monkeypatch.setattr(msi_helper, "verify_hash", lambda *args: None)

    def launch(path, started, *args):
        launched.append(path)
        started(
            0 if fault == "missing_process_identity" else 77,
            "" if fault == "missing_process_identity" else "observed-creation",
        )
        assert InstallationStore(workspace).runs()[0].pid == 77
        return 3010

    monkeypatch.setattr(msi_helper, "launch_msi", launch)
    assert (
        msi_helper.main(
            str(workspace),
            "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA" if fault == "invalid_id" else run.id,
        )
        == 0
    )
    if fault == "success":
        assert results == [{"code": 3010}]
        assert store.runs()[0].pid == 77
    else:
        issue = (
            Issue.HASH
            if fault == "bad_hash"
            else Issue.OUTCOME_UNKNOWN
            if fault == "missing_process_identity"
            else Issue.INSTALLER
        )
        assert results == [{"issue": issue.value}]
        assert store.runs()[0] == run
    assert bool(launched) == (fault in {"success", "missing_process_identity"})
    assert artifact.read_bytes() == b"fixture-not-an-installer"


@pytest.mark.parametrize(
    "flag,arguments,module",
    [
        (
            "--config-password",
            ["id", "new", "old", "generation", "namespace", "state"],
            "password_helper",
        ),
        ("--verify-installer", ["C:/fixture.msi"], "trust_helper"),
        ("--launch-installer", ["C:/fixture-state", "id"], "msi_helper"),
        ("--verify-configuration", ["C:/fixture-state"], "config_verification"),
    ],
)
def test_entrypoint_helper_dispatch_never_creates_widgets(
    monkeypatch, flag, arguments, module
):
    import importlib

    calls, prepared = [], []
    helper = importlib.import_module("rclone_manager." + module)
    monkeypatch.setattr(
        main, "prepare_external_program_runtime", lambda: prepared.append(True)
    )
    monkeypatch.setattr(
        main.wx,
        "App",
        lambda *args: pytest.fail("No-GUI helper must not create wx.App"),
    )
    monkeypatch.setattr(helper, "main", lambda *args: calls.append(args) or 7)
    monkeypatch.setattr("sys.argv", ["rclone-manager", flag, *arguments])
    assert main.main() == 7
    assert prepared == [True]
    assert (
        calls == [(arguments,)]
        if module == "password_helper"
        else calls == [tuple(arguments)]
    )


def test_source_trust_helper_entrypoint_writes_only_pipe_result(monkeypatch):
    import runpy
    import sys

    from rclone_manager.infrastructure import windows_trust

    writes = []

    def write(handle, pointer, size, count, overlapped):
        writes.append(c.string_at(pointer, size))
        c.cast(count, c.POINTER(w.DWORD)).contents.value = size
        return True

    kernel = library(GetStdHandle=lambda *args: 1, WriteFile=write)
    monkeypatch.setattr(
        windows_trust,
        "verify_signature",
        lambda path: {"status": -1, "publisher": "", "certificate_sha256": ""},
    )
    monkeypatch.setattr(c, "WinDLL", lambda *args, **kwargs: kernel)
    monkeypatch.setattr("sys.argv", ["trust_helper", "C:/fixture/not-executed.msi"])
    monkeypatch.delitem(sys.modules, "rclone_manager.trust_helper")
    with pytest.raises(SystemExit) as result:
        runpy.run_module("rclone_manager.trust_helper", run_name="__main__")
    assert result.value.code == 0
    assert b'"status": -1' in writes[0]
