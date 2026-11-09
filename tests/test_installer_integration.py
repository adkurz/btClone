"""Exercise the Inno Setup definition with a disposable per-user installation."""

import subprocess
import sys
import time
import uuid
import winreg
from pathlib import Path

import pytest
import win32con
import win32event
import win32file
from packaging.version import Version


@pytest.mark.integration
def test_real_installer_preserves_files_and_requires_closed_application(
    monkeypatch, tmp_path
):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    from installer import compile_setup, compiler_version, find_compiler

    try:
        compiler = find_compiler(None)
    except ValueError as exc:
        pytest.skip(str(exc))
    compiler_version(compiler)
    identity = f"btClone-Setup-Test-{uuid.uuid4().hex}"
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{identity}_is1"
    definition = (root / "installer/btClone.iss").read_text(encoding="utf-8")
    script = tmp_path / "installer.iss"
    script.write_text(
        definition.replace("btClone.AdrianKurz", identity), encoding="utf-8"
    )
    source = tmp_path / "PyInstaller payload ä"
    runtime = source / "_internal"
    runtime.mkdir(parents=True)
    (source / "btClone.exe").write_bytes(b"test executable payload")
    (runtime / "test-runtime.dll").write_bytes(b"test runtime payload")
    destination = tmp_path / "Program files ä"
    installed_exe = destination / "btClone.exe"
    unrelated = destination / "unrelated.txt"
    state = tmp_path / "user-state.conf"
    state.write_bytes(b"state canary")

    def build(version):
        setup = tmp_path / f"btClone-{version}-setup-windows-x64.exe"
        return compile_setup(compiler, script, source, setup, Version(version))

    silent = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]

    def install(setup):
        return subprocess.run(
            [
                str(setup),
                *silent,
                "/LANG=english",
                f"/DIR={destination}",
                f"/GROUP={identity}",
            ],
            timeout=45,
        ).returncode

    def uninstall():
        (executable,) = destination.glob("unins*.exe")
        return subprocess.run([str(executable), *silent], timeout=45).returncode

    first = build("1.2.3rc1")
    destination.mkdir()
    unrelated.write_bytes(b"unrelated user file")
    assert install(first) != 0
    assert not installed_exe.exists()
    assert unrelated.read_bytes() == b"unrelated user file"
    unrelated.unlink()

    try:
        assert install(first) == 0
        assert (
            destination / "_internal/test-runtime.dll"
        ).read_bytes() == b"test runtime payload"
        unrelated.write_bytes(b"unrelated user file")
        (source / "btClone.exe").write_bytes(b"updated executable payload")
        update = build("1.2.3")
        mutex = win32event.CreateMutex(None, False, r"Local\btClone.Setup.Application")
        try:
            assert install(update) != 0
            assert uninstall() != 0
            assert installed_exe.read_bytes() == b"test executable payload"
        finally:
            mutex.Close()
        assert install(update) == 0
        assert installed_exe.read_bytes() == b"updated executable payload"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as registration:
            assert winreg.QueryValueEx(registration, "DisplayVersion")[0] == "1.2.3"
    finally:
        if list(destination.glob("unins*.exe")):
            assert uninstall() == 0
    # Inno removes the original uninstaller after its temporary process exits.
    deadline = time.monotonic() + 10
    while list(destination.glob("unins*.exe")) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not list(destination.glob("unins*.exe"))
    with pytest.raises(FileNotFoundError):
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)
    assert not installed_exe.exists()
    assert unrelated.read_bytes() == b"unrelated user file"
    assert state.read_bytes() == b"state canary"


@pytest.mark.integration
def test_installer_runs_consented_purge_before_removing_program(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    from installer import compile_setup, compiler_version, find_compiler

    try:
        compiler = find_compiler(None)
    except ValueError as exc:
        pytest.skip(str(exc))
    compiler_version(compiler)
    identity = f"btClone-Purge-Test-{uuid.uuid4().hex}"
    state, private = tmp_path / "local", tmp_path / "roaming"
    pending = state / "mount-cache" / "pending.dat"
    pending.parent.mkdir(parents=True)
    pending.write_bytes(b"not uploaded")
    helper = tmp_path / "purge.py"
    helper.write_text(
        "from pathlib import Path\n"
        "from btclone.infrastructure.uninstall_data import remove_user_data\n"
        f"remove_user_data(Path({str(state)!r}), Path({str(private)!r}))\n",
        encoding="utf-8",
    )
    definition = (root / "installer/btClone.iss").read_text(encoding="utf-8")
    python = sys.executable.replace("'", "''")
    helper_path = str(helper).replace("'", "''")
    command = f"'{python}', '\"{helper_path}\"'"
    # Exercise the real uninstall event with suppressed dialogs supplying Yes
    # and a helper explicitly bound to disposable roots, never live user data.
    definition = (
        definition.replace("btClone.AdrianKurz", identity)
        .replace(" or UninstallSilent", "")
        .replace("MB_DEFBUTTON2, IDNO", "MB_DEFBUTTON2, IDYES")
        .replace(
            "ExpandConstant('{app}\\{#MyAppExeName}'), '--remove-user-data=confirmed'",
            command,
        )
    )
    script = tmp_path / "installer.iss"
    script.write_text(definition, encoding="utf-8")
    source, destination = tmp_path / "payload", tmp_path / "installed"
    source.mkdir()
    (source / "btClone.exe").write_bytes(b"test executable payload")
    installed = destination / "btClone.exe"
    setup = tmp_path / "btClone-1.2.3-setup-windows-x64.exe"
    compile_setup(compiler, script, source, setup, Version("1.2.3"))
    silent = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    subprocess.run(
        [
            str(setup),
            *silent,
            "/LANG=english",
            f"/DIR={destination}",
            f"/GROUP={identity}",
        ],
        check=True,
        timeout=45,
    )

    def uninstall() -> int:
        (executable,) = destination.glob("unins*.exe")
        return subprocess.run([str(executable), *silent], timeout=45).returncode

    handle = win32file.CreateFile(
        str(pending), win32con.GENERIC_READ, 0, None, win32con.OPEN_EXISTING, 0, None
    )
    try:
        try:
            assert uninstall() != 0
            assert installed.is_file() and pending.is_file()
        finally:
            handle.Close()
    finally:
        assert uninstall() == 0
    assert not installed.exists() and not state.exists()
