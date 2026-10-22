"""Isolated fixtures: no production state, config files, credentials or clouds."""

import os
import shutil
import threading
import uuid
from pathlib import Path

import pytest


@pytest.fixture
def rclone_defaults():
    from btclone.domain.transfers import TransferDefaults

    return TransferDefaults(0, 4, 8, -1, False)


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
    directory = os.environ.get("BTCLONE_REVIEW_DIR")
    root = (
        Path(directory)
        if directory
        else Path(__file__).resolve().parents[1] / "target/phase2-review"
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
def configs(workspace, external_rclone):
    from btclone.application.configurations import ConfigBindingService
    from btclone.infrastructure.config_repository import ConfigRepository
    from btclone.infrastructure.credentials import WindowsCredentialStore
    from btclone.infrastructure.dependencies import WindowsDependencies
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    cancel = threading.Event()
    service = ConfigBindingService(
        ConfigRepository(workspace / "state"),
        WindowsCredentialStore(),
        cancel,
        workspace / "private",
        namespace=f"btClone-test-{uuid.uuid4()}",
    )
    service.executable = WindowsDependencies(cancel).rclone(external_rclone)
    yield service, workspace
    for reference in service.repository.references():
        assert reference.namespace == service.namespace
        service.secrets.delete(reference)
