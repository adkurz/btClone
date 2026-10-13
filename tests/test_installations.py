"""Installation orchestration failures; real extraction/probes are marked explicitly."""

import hashlib
import shutil
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from rclone_manager.domain.installation import Dependency, Stage
from rclone_manager.domain.models import Assessment, Issue, OperationError, State
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.dependency_installer import DependencyInstaller
from rclone_manager.infrastructure.installation_files import InstallationFiles
from rclone_manager.infrastructure.installation_store import InstallationStore
from rclone_manager.infrastructure.settings import SqliteSettings


class Probe:
    """Absence/installer outcomes only in tests; PE/rclone probes remain real."""

    def __init__(self, cancel):
        self.real = WindowsDependencies(cancel)
        self.current = Assessment(State.MISSING, Issue.MISSING)
        self.paths = ()

    def candidates(self):
        return self.paths

    def rclone(self, path):
        return self.real.rclone(path)

    def winfsp(self):
        return self.current


def setup(workspace):
    cancel = threading.Event()
    store = InstallationStore(workspace)
    files = InstallationFiles(workspace, workspace / "programs")
    probe = Probe(cancel)
    backend = DependencyInstaller(store, probe, files, cancel)
    return backend, probe, store


def local_msi(backend, monkeypatch):
    data = bytes.fromhex("d0cf11e0a1b11ae1") + b"test-only-MSI"
    backend.artifacts[Dependency.WINFSP] = replace(
        backend.artifacts[Dependency.WINFSP],
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda artifact, target, progress: target.write_bytes(data),
    )
    monkeypatch.setattr(
        "rclone_manager.infrastructure.dependency_installer.verify_msi",
        lambda *args: None,
    )
    monkeypatch.setattr(
        "rclone_manager.infrastructure.dependency_installer.boot_identity",
        lambda cancel: "boot-before",
    )


@pytest.mark.integration
def test_existing_external_rclone_prevents_download(
    workspace, external_rclone, monkeypatch
):
    backend, probe, store = setup(workspace)
    probe.paths = (external_rclone,)
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda *args: pytest.fail("Existing rclone must not cause a download"),
    )
    with pytest.raises(OperationError) as failure:
        backend.install(backend.offer(Dependency.RCLONE), lambda value: None)
    assert failure.value.issue == Issue.ALREADY_INSTALLED
    assert store.runs() == () and not backend.files.staging.exists()


@pytest.mark.parametrize("state", [State.READY, State.FAILED, State.INVALID])
def test_winfsp_present_or_uncertain_never_reinstalled(workspace, monkeypatch, state):
    backend, probe, _ = setup(workspace)
    probe.current = Assessment(state)
    monkeypatch.setattr(
        backend.downloader, "download", lambda *args: pytest.fail("Must not download")
    )
    with pytest.raises(OperationError) as failure:
        backend.install(backend.offer(Dependency.WINFSP), lambda value: None)
    assert failure.value.issue == Issue.ALREADY_INSTALLED


@pytest.mark.parametrize("issue", [Issue.DOWNLOAD, Issue.HASH, Issue.CANCELLED])
def test_failure_cleans_staging_and_preserves_settings(workspace, monkeypatch, issue):
    preferences = SqliteSettings(workspace)
    before = preferences.path.read_bytes()
    backend, _, store = setup(workspace)

    def failed(artifact, target, progress):
        target.write_bytes(b"partial")
        raise OperationError(issue)

    monkeypatch.setattr(backend.downloader, "download", failed)
    events = []
    with pytest.raises(OperationError) as failure:
        backend.install(backend.offer(Dependency.RCLONE), events.append)
    assert failure.value.issue == issue
    assert store.runs() == () and store.records() == ()
    assert list(backend.files.staging.iterdir()) == []
    assert preferences.path.read_bytes() == before
    assert events[-1].stage == (
        Stage.CANCELLED if issue == Issue.CANCELLED else Stage.FAILED
    )


@pytest.mark.parametrize(
    "code,expected",
    [
        (0, Stage.READY),
        (3010, Stage.RESTART_REQUIRED),
        (1602, Stage.CANCELLED),
        (1603, Stage.FAILED),
        (1641, Stage.UNKNOWN),
    ],
)
def test_msi_exit_requires_real_redetection_and_persists_restart(
    workspace, monkeypatch, code, expected
):
    backend, probe, store = setup(workspace)
    local_msi(backend, monkeypatch)

    def execute(state, identifier, cancel):
        assert store.runs()[0].stage == Stage.INSTALLING
        assert store.runs()[0].boot == "boot-before"
        probe.current = Assessment(
            State.READY, path="C:\\test-only\\winfsp.dll", version="2.1.25156.0"
        )
        return code

    monkeypatch.setattr(
        "rclone_manager.infrastructure.dependency_installer.run_installer", execute
    )
    events = []
    if code in (0, 3010):
        result = backend.install(backend.offer(Dependency.WINFSP), events.append)
        assert result.restart_required == (code == 3010)
        assert store.records()[0].restart_boot == (
            "boot-before" if code == 3010 else ""
        )
    else:
        with pytest.raises(OperationError):
            backend.install(backend.offer(Dependency.WINFSP), events.append)
    assert events[-1].stage == expected
    assert bool(store.runs()) == (expected == Stage.UNKNOWN)


def test_installer_exit_without_runtime_is_unknown_and_no_repeat(
    workspace, monkeypatch
):
    backend, _, store = setup(workspace)
    local_msi(backend, monkeypatch)
    monkeypatch.setattr(
        "rclone_manager.infrastructure.dependency_installer.run_installer",
        lambda *args: 0,
    )
    with pytest.raises(OperationError) as failure:
        backend.install(backend.offer(Dependency.WINFSP), lambda value: None)
    assert failure.value.issue == Issue.OUTCOME_UNKNOWN
    run = store.runs()[0]
    assert Path(run.directory, "artifact.bin").exists()
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda *args: pytest.fail("Unknown installer must not repeat"),
    )
    with pytest.raises(OperationError):
        backend.install(backend.offer(Dependency.WINFSP), lambda value: None)


def test_interrupted_download_cleanup_and_unknown_launch_reboot_reconciliation(
    workspace, monkeypatch
):
    backend, probe, store = setup(workspace)
    run = backend.files.prepare(backend.offer(Dependency.WINFSP))
    store.save_run(replace(run, stage=Stage.DOWNLOADING))
    Path(run.directory, "artifact.part").write_bytes(b"partial")
    backend.reconcile(lambda value: None)
    assert store.runs() == () and not Path(run.directory).exists()
    run = backend.files.prepare(backend.offer(Dependency.WINFSP))
    store.save_run(replace(run, stage=Stage.UNKNOWN, boot="old-boot"))
    monkeypatch.setattr(
        "rclone_manager.infrastructure.dependency_installer.boot_identity",
        lambda cancel: "old-boot",
    )
    backend.reconcile(lambda value: None)
    assert store.runs()
    probe.current = Assessment(
        State.READY, version="2.1.25156.0", path="C:\\test-only\\winfsp.dll"
    )
    monkeypatch.setattr(
        "rclone_manager.infrastructure.dependency_installer.boot_identity",
        lambda cancel: "new-boot",
    )
    backend.reconcile(lambda value: None)
    assert store.runs() == () and store.records()[0].ownership == "shared_external"


@pytest.mark.integration
def test_reviewed_rclone_real_extract_probe_commit_and_restart(
    workspace, monkeypatch, reviewed_rclone
):
    archive = reviewed_rclone
    preferences = SqliteSettings(workspace)
    before = preferences.path.read_bytes()
    backend, _, store = setup(workspace)
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda artifact, target, progress: shutil.copyfile(archive, target),
    )
    events = []
    result = backend.install(backend.offer(Dependency.RCLONE), events.append)
    assert (
        result.assessment.state == State.READY and result.assessment.version == "1.75.1"
    )
    assert result.record.ownership == "app_assisted"
    assert Path(result.record.path).is_file()
    assert store.runs() == () and events[-1].stage == Stage.READY
    assert preferences.path.read_bytes() == before
    restarted = WindowsDependencies(threading.Event(), InstallationStore(workspace))
    assert result.record.path in restarted.candidates()
    assert restarted.rclone(result.record.path).ownership == "app_assisted"


@pytest.mark.integration
def test_failure_after_real_rclone_commit_reconciles_without_overwrite(
    workspace, monkeypatch, reviewed_rclone
):
    archive = reviewed_rclone
    backend, _, store = setup(workspace)
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda artifact, target, progress: shutil.copyfile(archive, target),
    )
    finish = store.finish
    monkeypatch.setattr(
        store,
        "finish",
        lambda *args: (_ for _ in ()).throw(OperationError(Issue.STATE_STORAGE)),
    )
    with pytest.raises(OperationError):
        backend.install(backend.offer(Dependency.RCLONE), lambda value: None)
    run = store.runs()[0]
    assert run.stage == Stage.UNKNOWN and run.executable_sha256
    assert Path(run.destination).is_file()
    monkeypatch.setattr(store, "finish", finish)
    backend.reconcile(lambda value: None)
    assert store.runs() == () and Path(run.destination).is_file()


def test_prelaunch_winfsp_cleanup_failure_can_be_rechecked(workspace, monkeypatch):
    backend, _, store = setup(workspace)
    cleanup = backend.files.cleanup

    def failed_download(*args):
        raise OperationError(Issue.DOWNLOAD)

    def busy_cleanup(*args):
        raise OperationError(Issue.CLEANUP)

    monkeypatch.setattr(backend.downloader, "download", failed_download)
    monkeypatch.setattr(backend.files, "cleanup", busy_cleanup)
    with pytest.raises(OperationError):
        backend.install(backend.offer(Dependency.WINFSP), lambda value: None)
    assert store.runs()[0].stage == Stage.UNKNOWN and not store.runs()[0].boot
    monkeypatch.setattr(backend.files, "cleanup", cleanup)
    backend.reconcile(lambda value: None)
    assert store.runs() == ()
