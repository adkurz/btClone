"""Local namespaces cannot hide protected storage behind configured wrappers."""

import threading
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import pywintypes
from test_transfer_safety import safety as safety
from test_transfers import run

from btclone.application.transfer_safety import local_path, prepare
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint
from btclone.infrastructure import transfer_local, transfer_process
from btclone.infrastructure.transfer_local import local_root, validate_trees


@pytest.mark.parametrize(
    "value",
    [
        "\\\\?\\C:\\data",
        "\\\\.\\C:\\data",
        "\\\\?\\UNC\\server\\share\\data",
        "//?/C:/data",
        "\\\\server\\share\\data",
        "C:\\",
        "C:\\data:stream",
        "C:\\data\\..\\other",
        "C:\\NUL",
        "C:\\data.",
    ],
)
def test_unsupported_roots_are_rejected_before_filesystem_inspection(
    monkeypatch, value
):
    inspect = MagicMock(side_effect=AssertionError("Unsupported namespace inspected"))
    monkeypatch.setattr(Path, "lstat", inspect)
    for check in (lambda: local_path(value, ()), lambda: validate_trees((value,))):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            check()
    inspect.assert_not_called()


@pytest.mark.parametrize(
    "error", [OSError("private"), pywintypes.error(5, "drive", "private")]
)
def test_drive_inspection_errors_use_the_safe_transfer_issue(monkeypatch, error):
    monkeypatch.setattr(transfer_local, "local_absolute", MagicMock(side_effect=error))
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        local_root("C:/data")


def test_resolved_namespace_is_checked_too(safety, monkeypatch):
    _, _, _, _, root = safety
    monkeypatch.setattr(
        Path, "resolve", lambda self: Path("\\\\?\\" + str(root / "src"))
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        local_path(str(root / "src"), ())


@pytest.mark.parametrize("backend", ["alias", "crypt", "chunker", "local"])
@pytest.mark.parametrize("role", ["source", "destination"])
@pytest.mark.parametrize("protected", ["configuration", "physical", "state", "private"])
def test_configured_namespaces_cannot_hide_any_protected_root(
    safety, backend, role, protected
):
    remotes, profile, definitions, rows, root = safety
    targets = {
        "configuration": root,
        "physical": root / "physical",
        "state": root / "state",
        "private": root / "private",
    }
    for path in targets.values():
        path.mkdir(exist_ok=True)
    remotes.snapshot()[0].observation.target = str(targets["physical"] / "active.conf")
    target = "\\\\?\\" + str(targets[protected])
    if backend == "local":
        definitions["first"] = {"type": "local"}
        definitions["wrapped"] = {"type": "alias", "remote": "first:" + target}
    else:
        definitions["first"] = {"type": "alias", "remote": target}
        definitions["wrapped"] = {"type": backend, "remote": "first:"}
    before = {name: dict(fields) for name, fields in definitions.items()}
    profile = replace(profile, source=Endpoint(str(root / "src")))
    profile = replace(profile, **{role: Endpoint("", rows[2].remote_id)})
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, profile)
    assert definitions == before


def test_final_process_scan_refuses_extended_roots_before_launch(safety, monkeypatch):
    _, _, _, _, root = safety

    @contextmanager
    def executable(*args):
        yield Path("C:/rclone.exe")

    monkeypatch.setattr(transfer_process, "verified_executable", executable)
    launch = MagicMock(side_effect=AssertionError("Unsafe transfer launch"))
    monkeypatch.setattr(transfer_process.subprocess, "Popen", launch)
    process = transfer_process.TransferProcess(
        SimpleNamespace(), run(), ("\\\\?\\" + str(root / "src"),)
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        process.start("source", "destination", "", threading.Event())
    launch.assert_not_called()
    assert process.process is None


def test_wrapper_join_cannot_discard_an_unsupported_configured_namespace(safety):
    remotes, profile, definitions, rows, root = safety
    definitions["first"] = {"type": "alias", "remote": "\\\\?\\" + str(root)}
    definitions["wrapped"] = {"type": "alias", "remote": "first:" + str(root / "src")}
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, replace(profile, source=Endpoint("", rows[2].remote_id)))


def test_configured_drive_root_can_still_supply_an_ordinary_subdirectory(safety):
    remotes, profile, definitions, rows, root = safety
    definitions["first"] = {"type": "alias", "remote": root.anchor}
    relative = (root / "src").relative_to(root.anchor).as_posix()
    prepared = prepare(
        remotes, replace(profile, source=Endpoint(relative, rows[0].remote_id))
    )
    assert prepared.local_roots == (str(root / "src"),)
