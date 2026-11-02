"""Isolated fixtures: no production state, config files, credentials or clouds."""

import os
import shutil
import threading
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
    if path.exists():
        shutil.rmtree(path)


@pytest.fixture
def external_rclone():
    path = shutil.which("rclone.exe")
    if not path:
        pytest.skip("Real external rclone is unavailable")
    return str(Path(path).resolve(strict=True))


def reviewed_path(name):
    from btclone.domain.installation import Dependency
    from btclone.infrastructure.manifest import approved_artifacts

    artifacts = approved_artifacts()
    directory = os.environ.get("BTCLONE_REVIEW_DIR")
    root = (
        Path(directory)
        if directory
        else Path(__file__).resolve().parents[1]
        / "target"
        / (
            f"dependency-review-{artifacts[Dependency.RCLONE].version}"
            f"-{artifacts[Dependency.WINFSP].version}"
        )
    )
    path = root / name
    if not path.is_file():
        pytest.skip(
            "Reviewed official artifact is not cached; run scripts/verify_dependency_sources.py"
        )
    return path


@pytest.fixture
def reviewed_rclone():
    return reviewed_path("rclone.zip")


@pytest.fixture
def reviewed_winfsp():
    return reviewed_path("winfsp.msi")


@pytest.fixture
def reviewed_previous_rclone():
    """Keep a distinct real release for retained-write upgrade regressions."""
    from btclone.domain.installation import Artifact, Dependency

    version = "1.75.1"
    prefix = f"rclone-v{version}-windows-amd64/"
    # Preserve the signed, reviewed 2026-10-13 fixture independently of offers.
    artifact = Artifact(
        Dependency.RCLONE,
        version,
        f"https://downloads.rclone.org/v{version}/rclone-v{version}-windows-amd64.zip",
        "200eb602c126d82aa38b51e0f6b9ae837473ff99b51278d3f6f837574c494d6e",
        31488864,
        tuple(
            prefix + member
            for member in (
                "",
                "git-log.txt",
                "rclone.1",
                "rclone.exe",
                "README.html",
                "README.txt",
            )
        ),
    )
    path = Path(
        os.environ.get("BTCLONE_PREVIOUS_RCLONE_ZIP")
        or Path(__file__).resolve().parents[1] / "target/phase2-review/rclone.zip"
    )
    if not path.is_file():
        pytest.skip("Reviewed historical rclone 1.75.1 upgrade fixture is unavailable")
    return artifact, path


@pytest.fixture
def configs(workspace, external_rclone):
    from btclone.infrastructure.dependencies import WindowsDependencies

    service = config_service(workspace)
    service.executable = WindowsDependencies(service.cancel).rclone(external_rclone)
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
