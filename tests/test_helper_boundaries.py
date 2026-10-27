"""Password-helper dispatch and developer-only read-only trust verification."""

import ctypes as c
from ctypes import wintypes as w

import pytest
from native_faults import library

from btclone import main, trust_helper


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
    "flag,arguments,module",
    [
        (
            "--config-password",
            ["id", "new", "old", "generation", "namespace", "state"],
            "password_helper",
        ),
        ("--verify-configuration", ["C:/fixture-state"], "config_verification"),
    ],
)
def test_entrypoint_helper_dispatch_never_creates_widgets(
    monkeypatch, flag, arguments, module
):
    import importlib

    calls, prepared = [], []
    helper = importlib.import_module("btclone." + module)
    monkeypatch.setattr(
        main, "prepare_external_program_runtime", lambda: prepared.append(True)
    )
    monkeypatch.setattr(
        main.wx,
        "App",
        lambda *args: pytest.fail("No-GUI helper must not create wx.App"),
    )
    monkeypatch.setattr(helper, "main", lambda *args: calls.append(args) or 7)
    monkeypatch.setattr("sys.argv", ["btclone", flag, *arguments])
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

    from btclone.infrastructure import windows_trust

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
    monkeypatch.delitem(sys.modules, "btclone.trust_helper")
    with pytest.raises(SystemExit) as result:
        runpy.run_module("btclone.trust_helper", run_name="__main__")
    assert result.value.code == 0
    assert b'"status": -1' in writes[0]


@pytest.mark.parametrize(
    "flag,args",
    [
        ("--launch-installer", ["C:/fixture-state", "id"]),
        ("--verify-installer", ["C:/fixture.msi"]),
    ],
)
def test_removed_installer_flags_fail_before_application_start(monkeypatch, flag, args):
    monkeypatch.setattr("sys.argv", ["btclone", flag, *args])
    monkeypatch.setattr(
        main.wx, "App", lambda *args: pytest.fail("Unexpected GUI start")
    )
    with pytest.raises(SystemExit) as failure:
        main.main()
    assert failure.value.code == 2
