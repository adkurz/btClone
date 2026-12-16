"""Isolated fixtures: no production state, config files, credentials or clouds."""

import os
import shutil
import threading
import time
import uuid
from pathlib import Path

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Keep real config workflows and mocked unit harnesses in distinct layers."""
    for item in items:
        real = any(item.get_closest_marker(name) for name in ("integration", "native"))
        fixtures = item.fixturenames
        if (real and "unit_configs" in fixtures) or (
            not real and "configs" in fixtures
        ):
            raise pytest.UsageError(
                f"{item.nodeid}: real integration/native tests require configs; "
                "mocked mount unit tests require unit_configs"
            )


@pytest.fixture
def rclone_defaults():
    from btclone.domain.bisync import BisyncOptions
    from btclone.domain.transfers import TransferDefaults

    return TransferDefaults(
        0,
        4,
        8,
        -1,
        False,
        BisyncOptions(conflict_resolve="none", conflict_loser="num", check_sync="true"),
    )


@pytest.fixture
def workspace(tmp_path):
    # Native Windows policies require a physically local workspace parent.
    root = Path(__file__).resolve().parents[1] / "target" / "tests"
    root.mkdir(parents=True, exist_ok=True)
    path = root / str(uuid.uuid4())
    yield path
    deadline = time.monotonic() + 2
    while path.exists():
        try:
            shutil.rmtree(path)
            break
        except PermissionError as exc:
            # A recently closed Windows handle can briefly block directory deletion.
            if exc.winerror != 32 or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


@pytest.fixture
def external_rclone():
    path = shutil.which("rclone.exe")
    if not path:
        pytest.skip("Real external rclone is unavailable")
    return str(Path(path).resolve(strict=True))


@pytest.fixture
def reviewed_previous_rclone():
    """Keep a distinct real release for retained-write upgrade regressions."""
    from rclone_archive import PREVIOUS_RCLONE

    path = Path(
        os.environ.get("BTCLONE_PREVIOUS_RCLONE_ZIP")
        or Path(__file__).resolve().parents[1]
        / "target/test-fixtures/rclone-1.75.1.zip"
    )
    if not path.is_file():
        pytest.skip("Reviewed historical rclone 1.75.1 upgrade fixture is unavailable")
    return PREVIOUS_RCLONE, path


@pytest.fixture(scope="session")
def assess_external_rclone():
    """Share only successful fixture setup for the same installed binary."""
    from btclone.domain.models import Assessment, State
    from btclone.infrastructure.dependencies import WindowsDependencies

    cached = None

    def assess(path: str, cancel: threading.Event) -> Assessment:
        nonlocal cached
        probe = WindowsDependencies(cancel)
        try:
            info = Path(path).stat()
        except OSError:
            cached = None
            return probe.rclone(path)
        identity = (path, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        if cached is not None and cached[0] == identity:
            return cached[1]
        selection = probe.rclone(path)
        cached = (identity, selection) if selection.state == State.READY else None
        return selection

    return assess


@pytest.fixture
def configs(workspace, external_rclone, assess_external_rclone):
    service = config_service(workspace)
    service.executable = assess_external_rclone(external_rclone, service.cancel)
    yield service, workspace
    for reference in service.repository.references():
        assert reference.namespace == service.namespace
        service.secrets.delete(reference)


def config_service(workspace):
    """Keep isolated stores/namespaces identical in real and unit harnesses."""
    from btclone.application.configurations import ConfigBindingService
    from btclone.infrastructure.config_repository import ConfigRepository
    from btclone.infrastructure.credentials import WindowsCredentialStore
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    cancel = threading.Event()
    return ConfigBindingService(
        ConfigRepository(workspace / "state"),
        WindowsCredentialStore(),
        cancel,
        workspace / "private",
        namespace=f"btClone-test-{uuid.uuid4()}",
    )


@pytest.fixture
def unit_configs(workspace, monkeypatch):
    """Real isolated SQLite/Win32 storage, with no external binary or vault.

    Only mocked mount harnesses use this fixture. Unexpected process/vault work
    fails the test rather than silently becoming a real integration workflow.
    """
    from btclone.domain.models import Assessment, State
    from btclone.infrastructure.dependencies import WindowsDependencies

    def forbidden(*args, **kwargs):
        pytest.fail("Unit configuration harness accessed a process or credential store")

    monkeypatch.setattr("subprocess.Popen", forbidden)
    monkeypatch.setattr("btclone.infrastructure.credentials.backend", forbidden)
    monkeypatch.setattr(WindowsDependencies, "rclone", forbidden)
    monkeypatch.setattr(
        WindowsDependencies, "winfsp", lambda self: Assessment(State.READY)
    )
    service = config_service(workspace)
    service.executable = Assessment(
        State.READY, path=str(workspace / "unused-rclone.exe"), sha256="a" * 64
    )
    # Capability discovery is separately covered by the real config tests.
    monkeypatch.setattr(service, "protection_capable", lambda: True)
    yield service, workspace
    assert service.repository.references() == ()
