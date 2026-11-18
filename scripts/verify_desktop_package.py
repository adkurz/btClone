"""Disposable packaged login, activation and real mount shutdown probes."""

import argparse
import json
import shutil
import subprocess
import threading
import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pywintypes
import win32con
import win32gui
import win32gui_struct
import win32process

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.configurations import ConfigBindingService
from btclone.application.mounts import MountService
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.mounts import CacheMode, MountProfile, VfsSettings
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.settings import SqliteSettings

ROOT = Path(__file__).resolve().parents[1]


def wait_for(predicate, timeout: float = 40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.05)
    raise ValueError("Packaged desktop observation timed out")


def windows(pid: int) -> list[int]:
    result = []

    def collect(hwnd, extra):
        if win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            result.append(hwnd)

    win32gui.EnumWindows(collect, None)
    return result


def main_window(pid: int) -> int | None:
    """Find the owned wx frame by its native menu, including hidden startup.

    Configuration names change the caption. Never use that caption to select
    another process's window or an owned modal dialog; ambiguity fails closed.
    """
    frames = []
    for handle in windows(pid):
        try:
            # Verified against the pinned wxPython: native ComboLBox popups
            # expose a control ID through GetMenu, not a real frame menu.
            if (
                win32gui.GetClassName(handle) == "wxWindowNR"
                and win32gui.GetMenu(handle)
                and not win32gui.GetWindow(handle, win32con.GW_OWNER)
            ):
                frames.append(handle)
        except pywintypes.error as error:
            if error.winerror != 1400:
                raise
    if len(frames) > 1:
        raise ValueError("Ambiguous packaged main window")
    return frames[0] if frames else None


def menu_command(menu: int, caption: str) -> int:
    """Resolve one native action independently of inserted items or shortcuts."""
    label = caption.split("\t", 1)[0].replace("&", "")
    commands = []
    for index in range(win32gui.GetMenuItemCount(menu)):
        # Retain the pointed-to text storage until Unpack has decoded it.
        buffer, _text_storage = win32gui_struct.EmptyMENUITEMINFO(
            mask=win32con.MIIM_STRING | win32con.MIIM_ID
        )
        win32gui.GetMenuItemInfo(menu, index, True, buffer)
        item = win32gui_struct.UnpackMENUITEMINFO(buffer)
        if item.text.split("\t", 1)[0].replace("&", "") == label:
            commands.append(item.wID)
    if len(commands) != 1 or commands[0] < 0:
        raise ValueError("Missing or ambiguous native menu command")
    return commands[0]


def consent_button(dialog: int) -> int | None:
    """Locate the actual native Yes button; wx may use a TaskDialog control ID."""
    result = []

    def collect(hwnd, extra):
        if win32gui.GetClassName(hwnd) == "Button" and win32gui.GetWindowText(
            hwnd
        ).replace("&", "") in {"Yes", "Ja"}:
            result.append(hwnd)

    win32gui.EnumChildWindows(dialog, collect, None)
    return result[0] if len(result) == 1 else None


def verify(package: Path) -> Path:
    rclone = shutil.which("rclone.exe")
    if not rclone or not (package / "btClone.exe").is_file():
        raise ValueError("Built package and external rclone required")
    root = ROOT / "target" / ("desktop-package-" + uuid4().hex)
    prepare_directory(root)
    evidence = []
    for mode, language in (
        (ConfigProtectionMode.PLAINTEXT, Language.ENGLISH),
        (ConfigProtectionMode.ENCRYPTED, Language.ENGLISH),
    ):
        case = root / mode.value
        prepare_directory(case)
        config = ConfigBindingService(
            ConfigRepository(case / "state"),
            WindowsCredentialStore(),
            threading.Event(),
            case / "private",
            namespace="btClone-test-" + uuid4().hex,
        )
        config.executable = WindowsDependencies(config.cancel).rclone(
            str(Path(rclone).resolve())
        )
        process = None
        try:
            ConfigTransactions(config).create(
                case / "selected.conf",
                ConfigSourceMode.EXPLICIT_PATH,
                mode,
                "Disposable-desktop-package-unlock!"
                if mode == ConfigProtectionMode.ENCRYPTED
                else None,
            )
            remotes = RemoteService(config)
            remotes.begin("disk", "local", {})
            remote = next(r for r in remotes.list() if r.name == "disk")
            backend = case / "backend"
            backend.mkdir()
            payload = b"Packaged login exact content\x00\xff"
            (backend / "original.bin").write_bytes(payload)
            mounts = MountService(config)
            profile = MountProfile(
                str(uuid4()),
                remote.config_id,
                remote.remote_id,
                "packaged login",
                str(backend),
                "auto",
                vfs=VfsSettings(
                    cache_mode=CacheMode.WRITES,
                    write_back_s=1,
                    buffer_mib=4,
                    min_free_mib=16,
                ),
                automount=True,
            )
            mounts.save(profile)
            settings = SqliteSettings(config.repository.directory)
            settings.save(
                replace(
                    settings.load(),
                    selected=config.executable,
                    language=language,
                    close_to_tray=True,
                )
            )
            command = [
                str(package / "btClone.exe"),
                "--state-dir",
                str(config.repository.directory),
            ]
            process = subprocess.Popen(
                [*command, "--login"],
                cwd=case,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            def mounted(
                store=mounts.store, profile_id=profile.profile_id, payload=payload
            ):
                retained = store.previous(profile_id)
                if retained is None:
                    return False
                file = Path(retained[0] + "\\") / "original.bin"
                return file.exists() and file.read_bytes() == payload

            wait_for(mounted)
            retained = mounts.store.previous(profile.profile_id)
            if retained is None:
                raise ValueError("Packaged login lost its observed mount")
            target = Path(retained[0] + "\\")
            frame = wait_for(lambda process=process: main_window(process.pid))
            if win32gui.IsWindowVisible(frame):
                raise ValueError("Login startup unexpectedly showed the main window")
            subprocess.run(
                command,
                check=True,
                timeout=15,
                cwd=case,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            wait_for(lambda frame=frame: win32gui.IsWindowVisible(frame))
            (target / "uploaded.bin").write_bytes(payload + b" uploaded")
            wait_for(
                lambda backend=backend, payload=payload: (
                    (backend / "uploaded.bin").is_file()
                    and (backend / "uploaded.bin").read_bytes()
                    == payload + b" uploaded"
                )
            )
            win32gui.PostMessage(frame, win32con.WM_CLOSE, 0, 0)
            wait_for(lambda frame=frame: not win32gui.IsWindowVisible(frame))
            if not mounted():
                raise ValueError("Hiding stopped the owned mount")
            subprocess.run(
                command,
                check=True,
                timeout=15,
                cwd=case,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            wait_for(lambda frame=frame: win32gui.IsWindowVisible(frame))
            menu = win32gui.GetSubMenu(win32gui.GetMenu(frame), 0)
            exit_id = menu_command(menu, "Exit application")
            win32gui.PostMessage(frame, win32con.WM_COMMAND, exit_id, 0)
            dialog = wait_for(
                lambda process=process: next(
                    (
                        h
                        for h in windows(process.pid)
                        if win32gui.GetClassName(h) == "#32770"
                        and win32gui.IsWindowVisible(h)
                    ),
                    None,
                )
            )
            # Consent is confined to this disposable fixture's own dialog/files.
            button = wait_for(lambda dialog=dialog: consent_button(dialog), timeout=5)
            win32gui.PostMessage(button, win32con.BM_CLICK, 0, 0)
            if process.wait(timeout=30) != 0:
                raise ValueError("Packaged graceful Exit failed")
            if mounts.store.previous(profile.profile_id) is not None:
                raise ValueError("Packaged Exit left a retained launch")
            if (backend / "uploaded.bin").read_bytes() != payload + b" uploaded":
                raise ValueError("Packaged payload changed during shutdown")
            evidence.append(
                {
                    "mode": mode.value,
                    "language": language.value,
                    "login_mount": True,
                    "hidden_restore": True,
                    "second_instance": True,
                    "exact_payload": True,
                    "safe_exit": True,
                }
            )
        finally:
            if process is not None and process.poll() is None:
                # Only this fixture's manager and its kill-on-close Job.
                process.kill()
                process.wait(timeout=5)
            for reference in config.repository.references():
                if reference.namespace != config.namespace:
                    raise ValueError("Unexpected credential namespace")
                config.secrets.delete(reference)
    destination = root / "desktop-package-evidence.json"
    destination.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    print(verify(parser.parse_args().package.absolute()))
