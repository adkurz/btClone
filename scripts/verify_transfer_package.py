"""Drive real packaged transfer menus against disposable UUID-owned directories."""

import argparse
import ctypes
import json
import shutil
import subprocess
import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import commctrl
import pywintypes
import win32con
import win32gui
from verify_desktop_package import main_window, menu_command, wait_for, windows

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.configurations import ConfigBindingService
from btclone.application.remotes import RemoteService
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.transfer_store import TransferStore

ROOT = Path(__file__).resolve().parents[1]


def children(parent: int) -> list[int]:
    found: list[int] = []
    win32gui.EnumChildWindows(parent, lambda handle, _: found.append(handle), None)
    return found


def transfer_table(frame: int, caption: str) -> int:
    """Observe the native label/table pair after both controls are constructed."""

    def observe() -> int | None:
        try:
            label = next(
                (h for h in children(frame) if win32gui.GetWindowText(h) == caption),
                None,
            )
            if label is None:
                return None
            table = win32gui.GetWindow(label, win32con.GW_HWNDNEXT)
            if not table:
                return None
            if win32gui.GetClassName(table) != "SysListView32":
                raise ValueError("Native transfer label association is invalid")
            return table
        except pywintypes.error as error:
            # Native handles can expire between enumeration and inspection.
            if error.winerror != 1400:
                raise
            return None

    return wait_for(observe)


def select_transfer_profile(table: int) -> None:
    """Wait for the single fixture row and confirm its native selection."""

    def selected() -> bool:
        if win32gui.SendMessage(table, commctrl.LVM_GETITEMCOUNT, 0, 0) != 1:
            return False
        if win32gui.SendMessage(table, commctrl.LVM_GETSELECTEDCOUNT, 0, 0) == 1:
            return True
        # Target only this fixture's list control, without global keyboard input.
        win32gui.SendMessage(table, win32con.WM_KEYDOWN, win32con.VK_HOME, 0)
        return False

    wait_for(selected)


def review_text_control(dialog: int) -> int:
    """Wait for the native summary control after the dialog window is created."""
    return wait_for(
        lambda: next(
            (h for h in children(dialog) if win32gui.GetClassName(h) == "Edit"), None
        )
    )


def read_edit_text(control: int) -> str:
    """Read bounded native edit text across the owned package process boundary."""
    buffer = ctypes.create_unicode_buffer(8192)
    win32gui.SendMessageTimeout(
        control,
        win32con.WM_GETTEXT,
        len(buffer),
        ctypes.addressof(buffer),
        win32con.SMTO_ABORTIFHUNG,
        1000,
    )
    return buffer.value


def start_review(dialog: int, caption: str) -> None:
    """Wait for construction and preview readiness before the fixture confirms."""
    button = wait_for(
        lambda: next(
            (
                h
                for h in children(dialog)
                if win32gui.GetWindowText(h) == caption and win32gui.IsWindowEnabled(h)
            ),
            None,
        )
    )
    win32gui.PostMessage(button, win32con.BM_CLICK, 0, 0)


def verify(package: Path) -> Path:
    rclone = shutil.which("rclone.exe")
    if rclone is None or not (package / "btClone.exe").is_file():
        raise ValueError("Built package and external rclone required")
    root = ROOT / "target" / ("transfer-package-" + str(uuid4()))
    prepare_directory(root)
    evidence = []
    for mode in ConfigProtectionMode:
        for kind in (
            TransferKind.MOVE
            if mode == ConfigProtectionMode.ENCRYPTED
            else TransferKind.COPY,
            TransferKind.SYNC,
        ):
            language = Language.ENGLISH
            case = root / (mode.value + "-" + kind.value)
            prepare_directory(case)
            cancel = threading.Event()
            config = ConfigBindingService(
                ConfigRepository(case / "state"),
                WindowsCredentialStore(),
                cancel,
                case / "private",
                namespace="btClone-test-" + uuid4().hex,
            )
            config.executable = WindowsDependencies(cancel).rclone(
                str(Path(rclone).resolve())
            )
            process = None
            try:
                ConfigTransactions(config).create(
                    case / "selected.conf",
                    ConfigSourceMode.EXPLICIT_PATH,
                    mode,
                    "Disposable-transfer-package-unlock!"
                    if mode == ConfigProtectionMode.ENCRYPTED
                    else None,
                )
                src, backend = case / "source", case / "backend"
                src.mkdir()
                backend.mkdir()
                (backend / "current").mkdir()
                payload = b"Packaged transfer exact bytes\x00\xff" * 100
                (src / "payload.bin").write_bytes(payload)
                remotes = RemoteService(config)
                remotes.begin("package-target", "alias", {"remote": str(backend)})
                remote = remotes.list()[0]
                if kind == TransferKind.SYNC:
                    (backend / "current" / "stale.bin").write_bytes(
                        b"version this deletion"
                    )
                profile = replace(
                    TransferProfile.new(
                        remote.config_id,
                        "packaged transfer",
                        Endpoint(str(src)),
                        Endpoint("current", remote.remote_id),
                    ),
                    kind=kind,
                    max_delete=1,
                    backup=Endpoint("versions", remote.remote_id),
                )
                TransferService(config).save(profile)
                store = TransferStore(config.repository.directory)
                settings = SqliteSettings(config.repository.directory)
                settings.save(
                    replace(
                        settings.load(), selected=config.executable, language=language
                    )
                )
                process = subprocess.Popen(
                    [
                        str(package / "btClone.exe"),
                        "--state-dir",
                        str(config.repository.directory),
                    ],
                    cwd=case,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                frame = wait_for(lambda process=process: main_window(process.pid))
                _ = Translation(language).gettext
                table = transfer_table(frame, _("Transfer profiles"))
                select_transfer_profile(table)
                menu = win32gui.GetSubMenu(win32gui.GetMenu(frame), 3)
                start_id = menu_command(menu, _("Review and &start..."))
                wait_for(
                    lambda menu=menu, start_id=start_id: (
                        not win32gui.GetMenuState(menu, start_id, win32con.MF_BYCOMMAND)
                        & (win32con.MF_GRAYED | win32con.MF_DISABLED)
                    )
                )
                win32gui.PostMessage(frame, win32con.WM_COMMAND, start_id, 0)
                wait_for(
                    lambda store=store: (
                        store.history()
                        and store.history()[0].state == TransferState.REVIEW
                    )
                )
                if (backend / "current" / "payload.bin").exists():
                    raise ValueError("Packaged preview mutated the destination")
                dialog = wait_for(
                    lambda process=process, _=_: next(
                        (
                            h
                            for h in windows(process.pid)
                            if win32gui.GetWindowText(h)
                            == _("Review and start transfer")
                            and win32gui.IsWindowVisible(h)
                        ),
                        None,
                    )
                )
                review = review_text_control(dialog)
                text = read_edit_text(review)
                if str(src) not in text or "package-target:current" not in text:
                    raise ValueError("Packaged review did not identify both endpoints")
                start_review(dialog, _("&Start this transfer"))
                wait_for(
                    lambda store=store: (
                        store.history()
                        and store.history()[0].state == TransferState.SUCCEEDED
                    )
                )
                if (backend / "current" / "payload.bin").read_bytes() != payload:
                    raise ValueError("Packaged payload verification failed")
                if kind == TransferKind.MOVE and (src / "payload.bin").exists():
                    raise ValueError("Packaged move left the source file")
                if kind == TransferKind.SYNC:
                    completed = store.history()[0]
                    if (backend / "current" / "stale.bin").exists() or (
                        backend / "versions" / completed.run_id / "stale.bin"
                    ).read_bytes() != b"version this deletion":
                        raise ValueError("Packaged sync/version backup failed")
                file_menu = win32gui.GetSubMenu(win32gui.GetMenu(frame), 0)
                win32gui.PostMessage(
                    frame,
                    win32con.WM_COMMAND,
                    menu_command(file_menu, _("E&xit application\tCtrl+Q")),
                    0,
                )
                if process.wait(timeout=20):
                    raise ValueError("Packaged transfer Exit failed")
                evidence.append(
                    {
                        "mode": mode.value,
                        "language": language.value,
                        "kind": kind.value,
                        "preview": True,
                        "native_review": True,
                        "exact_readback": True,
                        "history": len(store.history()),
                    }
                )
            finally:
                if process and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
                for reference in config.repository.references():
                    if reference.namespace != config.namespace:
                        raise ValueError("Unexpected credential namespace")
                    config.secrets.delete(reference)
    destination = root / "transfer-package-evidence.json"
    destination.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    print(verify(parser.parse_args().package.absolute()))
