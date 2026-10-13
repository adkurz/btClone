"""Isolated fixtures: no production state, config files, credentials or clouds."""

import os
import shutil
import uuid
from pathlib import Path

import pytest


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
    directory = os.environ.get("RCLONE_MANAGER_REVIEW_DIR")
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
