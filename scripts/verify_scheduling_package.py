"""Drive the ordinary packaged scheduler with disposable public service setup."""

import argparse
import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import win32con
import win32gui
from verify_desktop_package import main_window, menu_command, wait_for, windows
from verify_transfer_package import children, read_edit_text, transfer_table

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.configurations import ConfigBindingService
from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language, NotificationMode
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.settings import SqliteSettings

ROOT = Path(__file__).resolve().parents[1]


def history_control(dialog: int, run_id: str) -> int | None:
    """Find the read-only history for the actual occurrence, independent of prose."""
    required = win32con.ES_READONLY | win32con.ES_MULTILINE
    matches = [
        control
        for control in children(dialog)
        if win32gui.GetClassName(control) == "Edit"
        and win32gui.GetWindowLong(control, win32con.GWL_STYLE) & required == required
        and run_id in read_edit_text(control)
    ]
    if len(matches) > 1:
        raise ValueError("Ambiguous packaged schedule history")
    return matches[0] if matches else None


def verify(package: Path) -> Path:
    rclone = shutil.which("rclone.exe")
    if not rclone or not (package / "btClone.exe").is_file():
        raise ValueError("Package and external rclone required")
    root = ROOT / "target" / ("scheduling-package-" + str(uuid4()))
    prepare_directory(root)
    evidence = []
    for source in ConfigSourceMode:
        for mode in ConfigProtectionMode:
            language = Language.ENGLISH
            case = root / (source.value + "-" + mode.value)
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
                # Source setup uses the real public workflows. For a default
                # source the exact approved environment is passed to the child.
                target = case / "selected.conf"
                environment = dict(os.environ)

                if source == ConfigSourceMode.RCLONE_DEFAULT:
                    environment["RCLONE_CONFIG"] = str(target)
                    # Use an explicit file for initial creation, then consent to
                    # its actual rclone-led default view under this test scope.
                    with patch.dict("os.environ", {"RCLONE_CONFIG": str(target)}):
                        ConfigTransactions(config).create(
                            target,
                            ConfigSourceMode.EXPLICIT_PATH,
                            mode,
                            "Disposable-package-schedule!"
                            if mode == ConfigProtectionMode.ENCRYPTED
                            else None,
                        )
                        config.accept(config.inspect(target, source, case).binding)
                else:
                    ConfigTransactions(config).create(
                        None if source == ConfigSourceMode.MANAGED_PRIVATE else target,
                        source,
                        mode,
                        "Disposable-package-schedule!"
                        if mode == ConfigProtectionMode.ENCRYPTED
                        else None,
                    )
                binding = config.repository.active()
                src, dst = case / "source", case / "destination"
                src.mkdir()
                payload = b"Packaged scheduler exact bytes\x00\xff"
                (src / "payload.bin").write_bytes(payload)
                transfers = TransferService(config)
                # Default source verification needs its approved context during
                # service setup as well as inside the actual packaged process.
                with patch.dict("os.environ", environment, clear=True):
                    profile = TransferProfile.new(
                        binding.config_id,
                        "packaged schedule",
                        Endpoint(str(src)),
                        Endpoint(str(dst)),
                    )
                    transfers.save(profile)
                    scheduler = Scheduler(transfers)
                    scheduler.save(
                        Schedule(
                            profile,
                            binding.source,
                            binding.path,
                            binding.cwd,
                            binding.location_context,
                            automatic_run=True,
                            state=ScheduleState.ENABLED,
                        ),
                        datetime.now(UTC) - timedelta(hours=2),
                    )
                settings = SqliteSettings(config.repository.directory)
                settings.save(
                    replace(
                        settings.load(),
                        selected=config.executable,
                        language=language,
                        notifications=NotificationMode.QUIET,
                    )
                )
                original = Path(binding.path).read_bytes()
                for restart in range(2):
                    process = subprocess.Popen(
                        [
                            str(package / "btClone.exe"),
                            "--state-dir",
                            str(config.repository.directory),
                        ],
                        cwd=case,
                        env=environment,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                    frame = wait_for(lambda process=process: main_window(process.pid))
                    _ = Translation(language).gettext
                    table = transfer_table(frame, _("Transfer profiles"))
                    wait_for(
                        lambda table=table: (
                            win32gui.SendMessage(table, 0x1004, 0, 0) == 1
                        )
                    )
                    if restart == 0:
                        wait_for(
                            lambda scheduler=scheduler: (
                                scheduler.store.history()
                                and scheduler.store.history()[0].state
                                == OccurrenceState.SUCCEEDED
                            ),
                            timeout=60,
                        )
                        if (dst / "payload.bin").read_bytes() != payload:
                            raise ValueError("Packaged scheduled payload mismatch")
                    else:
                        time.sleep(7)  # Allow a complete ordinary scheduler tick.
                    history = scheduler.store.history()
                    if len(history) != 1:
                        raise ValueError("Scheduled occurrence replayed")
                    run_id = history[0].run_id
                    if not run_id:
                        raise ValueError("Scheduled occurrence has no transfer run")
                    if Path(binding.path).read_bytes() != original:
                        raise ValueError("Packaged scheduler changed config bytes")
                    win32gui.SendMessage(
                        table, win32con.WM_KEYDOWN, win32con.VK_HOME, 0
                    )
                    menu = win32gui.GetSubMenu(win32gui.GetMenu(frame), 3)
                    schedule_id = menu_command(menu, _("Sc&hedule..."))
                    wait_for(
                        lambda menu=menu, schedule_id=schedule_id: (
                            not win32gui.GetMenuState(
                                menu, schedule_id, win32con.MF_BYCOMMAND
                            )
                            & win32con.MF_GRAYED
                        )
                    )
                    win32gui.PostMessage(frame, win32con.WM_COMMAND, schedule_id, 0)
                    dialog = wait_for(
                        lambda process=process, _=_: next(
                            (
                                h
                                for h in windows(process.pid)
                                if win32gui.GetWindowText(h) == _("Transfer schedule")
                            ),
                            None,
                        )
                    )
                    wait_for(
                        lambda dialog=dialog, run_id=run_id: history_control(
                            dialog, run_id
                        )
                    )
                    win32gui.PostMessage(dialog, win32con.WM_CLOSE, 0, 0)
                    wait_for(lambda dialog=dialog: not win32gui.IsWindow(dialog))
                    file_menu = win32gui.GetSubMenu(win32gui.GetMenu(frame), 0)
                    win32gui.PostMessage(
                        frame,
                        win32con.WM_COMMAND,
                        menu_command(file_menu, _("E&xit application\tCtrl+Q")),
                        0,
                    )
                    if process.wait(timeout=20):
                        raise ValueError("Packaged scheduling Exit failed")
                evidence.append(
                    {
                        "source": source.value,
                        "mode": mode.value,
                        "language": language.value,
                        "exact_readback": True,
                        "restart_no_replay": True,
                        "native_schedule_dialog": True,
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
    destination = root / "schedule-package-evidence.json"
    destination.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    print(verify(parser.parse_args().package.absolute()))
