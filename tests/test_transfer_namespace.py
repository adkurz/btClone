"""Local namespaces cannot hide protected storage behind configured wrappers."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import pywintypes
from test_transfer_safety import safety as safety

from btclone.application.transfer_safety import local_path, prepare
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferKind
from btclone.infrastructure import transfer_local
from btclone.infrastructure.transfer_local import local_root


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
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        local_path(value)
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
        local_path(str(root / "src"))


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


@pytest.mark.parametrize("role", ["source", "destination", "backup", "source_backup"])
@pytest.mark.parametrize("upstream", ["src", "disk:src", ":local,encoding=Raw:src"])
def test_nested_alias_checks_encoded_local_paths_in_every_role(safety, role, upstream):
    remotes, profile, definitions, rows, root = safety
    definitions["disk"] = {"type": "local", "encoding": "Raw"}
    definitions["first"] = {"type": "alias", "remote": upstream}
    definitions["wrapped"] = {"type": "alias", "remote": "first:"}
    profile = replace(
        profile, kind=TransferKind.BISYNC, source=Endpoint(str(root / "input"))
    )
    remote_id = rows[2].remote_id
    ordinary = replace(profile, **{role: Endpoint("Grüße 2026", remote_id)})
    assert str(root / "src" / "Grüße 2026") in prepare(remotes, ordinary).local_roots
    ambiguous = replace(
        profile, **{role: Endpoint("．．/state/mount-cache", remote_id)}
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, ambiguous)
