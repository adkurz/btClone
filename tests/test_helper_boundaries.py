"""Production helper dispatch and complete bounded private-pipe delivery."""

import ctypes as c
from ctypes import wintypes as w

import pytest
from native_faults import library

from btclone import main
from btclone.infrastructure import helper_output


@pytest.mark.parametrize(
    "flag,arguments,module",
    [
        (
            "--config-password",
            ["id", "new", "old", "generation", "namespace", "state"],
            "password_helper",
        ),
        ("--verify-configuration", ["C:/fixture-state"], "config_verification"),
        ("--ssh-host-key", ["localhost", "2222"], "ssh_host_key_helper"),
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
        if module in {"password_helper", "ssh_host_key_helper"}
        else calls == [tuple(arguments)]
    )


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
