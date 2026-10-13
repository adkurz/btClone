"""Real native consent/progress controls, with test-only injected installer outcomes."""

import queue
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import wx

from rclone_manager.application.installations import InstallationService
from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.installation import Dependency, Progress, Stage
from rclone_manager.domain.models import Assessment, Discovery, Language, State
from rclone_manager.infrastructure.activity import activity_logger
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.dependency_installer import DependencyInstaller
from rclone_manager.infrastructure.installation_files import InstallationFiles
from rclone_manager.infrastructure.installation_store import InstallationStore
from rclone_manager.infrastructure.localization import Translation
from rclone_manager.infrastructure.settings import SqliteSettings
from rclone_manager.ui.controller import Controller
from rclone_manager.ui.frame import MainFrame
from rclone_manager.ui.installation_controller import InstallationController
from rclone_manager.ui.installation_dialog import confirm_installation


def test_worker_and_cancellation_progress_cannot_overfill_mailbox():
    controller = InstallationController.__new__(InstallationController)
    controller.mailbox = queue.Queue(maxsize=1)
    controller.progress_lock = threading.Lock()

    def producer(stage):
        for amount in range(1000):
            controller.publish(Progress(Dependency.RCLONE, stage, amount))

    with ThreadPoolExecutor(max_workers=2) as executor:
        download = executor.submit(producer, Stage.DOWNLOADING)
        cancel = executor.submit(producer, Stage.CANCELLING)
        download.result(timeout=3)
        cancel.result(timeout=3)
    assert controller.mailbox.qsize() == 1


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_consent_decline_progress_labels_and_installer_cancel_boundary(
    workspace, language, monkeypatch
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    cancel, install_cancel = threading.Event(), threading.Event()
    store = SqliteSettings(workspace)
    before = store.path.read_bytes()
    backend = DependencyInstaller(
        InstallationStore(workspace),
        WindowsDependencies(install_cancel),
        InstallationFiles(workspace, workspace / "programs"),
        install_cancel,
    )
    service = PreferencesService(store, WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame, service, logger, cancel, (), InstallationService(backend), install_cancel
    )
    frame.Show()
    inspected = []

    def decline():
        dialogs = [
            item
            for item in wx.GetTopLevelWindows()
            if isinstance(item, wx.Dialog) and item.IsModal()
        ]
        if not dialogs:
            wx.CallLater(10, decline)
            return
        dialog = dialogs[0]
        children = list(dialog.GetChildren())
        details = next(item for item in children if isinstance(item, wx.TextCtrl))
        assert isinstance(children[children.index(details) - 1], wx.StaticText)
        assert backend.offer(Dependency.WINFSP).artifact.url in details.GetValue()
        assert backend.offer(Dependency.WINFSP).destination in details.GetValue()
        inspected.append(dialog.FindWindow(wx.ID_CANCEL).GetLabel())
        dialog.EndModal(wx.ID_CANCEL)

    try:
        monkeypatch.setattr(
            backend.downloader,
            "download",
            lambda *args: pytest.fail("Declining must not download"),
        )
        wx.CallLater(10, decline)
        assert not confirm_installation(frame, backend.offer(Dependency.WINFSP))
        assert inspected == [
            "Jetzt nicht" if language == Language.GERMAN else "Not now"
        ]
        assert not backend.files.staging.exists() and store.path.read_bytes() == before
        ui = owner.installations
        ui.discovered(Discovery((), Assessment(State.MISSING), None))
        assert frame.installation_window.buttons["install_rclone"].IsEnabled()
        assert frame.installation_window.buttons["install_winfsp"].IsEnabled()
        assert frame.installation_window.buttons["install_winfsp"].IsShown()
        assert not frame.installation_window.buttons["cancel_install"].IsShown()
        frame.notebook.SetSelection(3)
        frame.language.SetFocus()
        focused = wx.Window.FindFocus()
        ui.active = True
        owner.busy = True
        frame.installation_window.open()
        frame.installation_window.Close()
        assert not install_cancel.is_set() and owner.busy
        ui.publish(Progress(Dependency.WINFSP, Stage.DOWNLOADING, 1234, None))
        ui.poll()
        assert (
            "unbekannt" if language == Language.GERMAN else "unknown"
        ) in frame.installation_status.text
        assert frame.installation_window.buttons["cancel_install"].IsEnabled()
        assert frame.installation_window.buttons["cancel_install"].IsShown()
        assert (
            frame.installation_window.installation_status.text
            == frame.installation_status.text
        )
        assert wx.Window.FindFocus() == focused
        assert not frame.installation_window.IsShown()
        ui.publish(Progress(Dependency.WINFSP, Stage.INSTALLING))
        ui.poll()
        assert not frame.installation_window.buttons["cancel_install"].IsEnabled()
        for amount in range(1000):
            ui.publish(Progress(Dependency.WINFSP, Stage.DOWNLOADING, amount, 1000))
        assert ui.mailbox.qsize() == 1
        ui.publish(Progress(Dependency.WINFSP, Stage.UNKNOWN))
        ui.publish(Progress(Dependency.RCLONE, Stage.READY))
        ui.poll()
        owner.busy = False
        ui.enable()
        assert not frame.installation_window.buttons["install_rclone"].IsEnabled()
        assert not frame.installation_window.buttons["install_winfsp"].IsEnabled()
        owner._close(wx.CloseEvent())
        assert install_cancel.is_set()
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        if not frame.IsBeingDeleted():
            frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.integration
def test_native_accept_real_rclone_install_then_explicit_selection(
    workspace, reviewed_rclone, monkeypatch
):
    """Only host discovery/download are isolated; extraction/probes/storage/UI are real."""
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    cancel, install_cancel = threading.Event(), threading.Event()
    journal = InstallationStore(workspace)

    class IsolatedDiscovery(WindowsDependencies):
        def candidates(self):
            return tuple(
                record.path
                for record in journal.records()
                if record.dependency == Dependency.RCLONE
            )

    probe = IsolatedDiscovery(install_cancel, journal)
    backend = DependencyInstaller(
        journal,
        probe,
        InstallationFiles(workspace, workspace / "programs"),
        install_cancel,
    )
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda artifact, target, progress: shutil.copyfile(reviewed_rclone, target),
    )
    store = SqliteSettings(workspace)
    service = PreferencesService(store, IsolatedDiscovery(cancel, journal))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(Language.GERMAN), Language.GERMAN)
    owner = Controller(
        frame, service, logger, cancel, (), InstallationService(backend), install_cancel
    )
    frame.Show()

    def pump(condition):
        deadline = time.monotonic() + 15

        def check():
            if condition() or time.monotonic() >= deadline:
                app.ExitMainLoop()
            else:
                wx.CallLater(10, check)

        wx.CallLater(10, check)
        app.MainLoop()
        assert condition()

    def accept():
        dialogs = [
            item
            for item in wx.GetTopLevelWindows()
            if isinstance(item, wx.Dialog) and item.IsModal()
        ]
        if dialogs:
            dialogs[0].EndModal(wx.ID_OK)
        else:
            wx.CallLater(10, accept)

    try:
        owner.refresh()
        pump(lambda: not owner.busy)
        assert frame.installation_window.buttons["install_rclone"].IsEnabled()
        wx.CallLater(10, accept)
        owner.installations.review(Dependency.RCLONE)
        pump(lambda: not owner.busy and bool(journal.records()))
        assert frame.installation_window.rclone_list.GetItemCount() == 1
        assert store.load().selected is None
        owner.select(wx.CommandEvent())
        pump(lambda: not owner.busy)
        assert store.load().selected.path == journal.records()[0].path
        assert store.load().selected.ownership == "app_assisted"
        restarted = PreferencesService(
            SqliteSettings(workspace), WindowsDependencies(cancel, journal)
        )
        assert restarted.discover().selected.state == State.READY
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()
