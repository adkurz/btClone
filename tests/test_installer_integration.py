"""Exercise the Inno Setup definition with a disposable per-user installation."""

import subprocess
import sys
import time
import uuid
import winreg
from contextlib import suppress
from pathlib import Path

import pytest
import win32con
import win32event
import win32file
from packaging.version import Version
from win32com.client import Dispatch
from win32com.shell import shell, shellcon

THEME_PROBE = """
procedure LogTheme;
begin
  Log(Format('btClone theme probe: %d %d %d', [Ord(IsDarkInstallMode),
    Ord(IsWinDark), Ord(HighContrastActive)]));
end;

function InitializeSetup: Boolean;
begin
  LogTheme;
  Result := True;
end;

function InitializeUninstall: Boolean;
begin
  LogTheme;
  Result := True;
end;
"""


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
    mutex_name = rf"Local\{identity}.Setup.Application"
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{identity}_is1"
    run_key = rf"Software\{identity}"
    startup = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP, None, 0))
    startup_link = startup / f"{identity}.lnk"
    definition = (root / "installer/btClone.iss").read_text(encoding="utf-8")
    script = tmp_path / "installer.iss"
    script.write_text(
        definition.replace("btClone.AdrianKurz", identity)
        .replace(r"Local\btClone.Setup.Application", mutex_name)
        .replace(r"{userstartup}\{#MyAppName}", rf"{{userstartup}}\{identity}")
        .replace(r"Software\Microsoft\Windows\CurrentVersion\Run", run_key)
        + THEME_PROBE,
        encoding="utf-8",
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

    setup_log = tmp_path / "setup.log"
    uninstall_log = tmp_path / "uninstall.log"
    silent = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]

    def assert_theme(log: Path, *, no_style: bool = False) -> None:
        _, marker, values = log.read_text(encoding="utf-8-sig").partition(
            "btClone theme probe: "
        )
        assert marker, "Inno Setup did not log the active theme"
        dark, windows_dark, high_contrast = map(int, values.splitlines()[0].split())
        assert dark == (windows_dark and not high_contrast and not no_style)

    def install(setup, *options):
        return subprocess.run(
            [
                str(setup),
                *silent,
                f"/LOG={setup_log}",
                "/LANG=english",
                f"/DIR={destination}",
                f"/GROUP={identity}",
                *options,
            ],
            timeout=45,
        ).returncode

    def uninstall():
        (executable,) = destination.glob("unins*.exe")
        return subprocess.run(
            [str(executable), *silent, f"/LOG={uninstall_log}"], timeout=45
        ).returncode

    first = build("1.2.3rc1")
    destination.mkdir()
    unrelated.write_bytes(b"unrelated user file")
    assert install(first) != 0
    assert not installed_exe.exists()
    assert unrelated.read_bytes() == b"unrelated user file"
    unrelated.unlink()

    try:
        assert install(first) == 0
        assert_theme(setup_log)
        assert not startup_link.exists()
        startup_link.write_bytes(b"unmanaged startup shortcut")
        assert install(first, "/NOSTYLE") == 0
        assert_theme(setup_log, no_style=True)
        assert startup_link.read_bytes() == b"unmanaged startup shortcut"
        startup_link.unlink()
        assert (
            destination / "_internal/test-runtime.dll"
        ).read_bytes() == b"test runtime payload"
        unrelated.write_bytes(b"unrelated user file")
        (source / "btClone.exe").write_bytes(b"updated executable payload")
        update = build("1.2.3")
        mutex = win32event.CreateMutex(None, False, mutex_name)
        try:
            assert install(update) != 0
            assert uninstall() != 0
            assert installed_exe.read_bytes() == b"test executable payload"
        finally:
            mutex.Close()
        state_dir = (
            Path(shell.SHGetFolderPath(0, shellcon.CSIDL_LOCAL_APPDATA, None, 0))
            / "btClone"
        )
        legacy = "btClone-" + uuid.uuid4().hex[:24]
        other = "btClone-" + uuid.uuid4().hex[:24]
        old_command = subprocess.list2cmdline(
            [str(installed_exe), "--login", "--state-dir", str(state_dir)]
        )
        other_command = subprocess.list2cmdline(
            [str(installed_exe), "--login", "--state-dir", str(tmp_path)]
        )
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as registration:
            winreg.SetValueEx(registration, legacy, 0, winreg.REG_SZ, old_command)
            winreg.SetValueEx(registration, other, 0, winreg.REG_SZ, other_command)
            assert install(update, "/MERGETASKS=autostart") == 0
            with pytest.raises(FileNotFoundError):
                winreg.QueryValueEx(registration, legacy)
            assert winreg.QueryValueEx(registration, other)[0] == other_command
        assert startup_link.is_file()
        shortcut = Dispatch("WScript.Shell").CreateShortcut(str(startup_link))
        assert Path(shortcut.TargetPath) == installed_exe
        assert shortcut.Arguments == "--login"
        assert Path(shortcut.WorkingDirectory) == destination
        assert install(update) == 0
        assert startup_link.is_file()
        assert install(update, "/MERGETASKS=!autostart") == 0
        assert not startup_link.exists()
        assert install(update, "/MERGETASKS=autostart") == 0
        assert startup_link.is_file()
        assert installed_exe.read_bytes() == b"updated executable payload"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as registration:
            assert winreg.QueryValueEx(registration, "DisplayVersion")[0] == "1.2.3"
    finally:
        try:
            if list(destination.glob("unins*.exe")):
                assert uninstall() == 0
            assert not startup_link.exists()
        finally:
            startup_link.unlink(missing_ok=True)
            with suppress(FileNotFoundError):
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, run_key)
    assert_theme(uninstall_log)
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
