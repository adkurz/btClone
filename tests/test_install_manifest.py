"""Malformed reviewed policy blocks installation rather than switching source."""

import json
from pathlib import Path

import pytest

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.manifest import approved_artifacts


@pytest.mark.parametrize(
    "mutation",
    [
        "version",
        "size",
        "bool",
        "host",
        "http",
        "cert",
        "duplicate",
        "missing",
        "members",
    ],
)
def test_manifest_rejects_unsafe_policy(tmp_path, monkeypatch, mutation):
    source = (
        Path(__file__).resolve().parents[1]
        / "src/rclone_manager/resources/dependency_sources.json"
    )
    data = json.loads(source.read_text(encoding="utf-8"))
    first, second = data["artifacts"]
    if mutation == "version":
        first["version"] = "../evil"
    elif mutation == "size":
        first["size"] = 129 * 1024 * 1024
    elif mutation == "bool":
        first["size"] = True
    elif mutation == "host":
        first["url"] = first["url"].replace(
            "downloads.rclone.org", "downloads.rclone.org.attacker.invalid"
        )
    elif mutation == "http":
        second["url"] = second["url"].replace("https:", "http:")
    elif mutation == "cert":
        second["certificate_sha256"] = ""
    elif mutation == "duplicate":
        data["artifacts"].append(first)
    elif mutation == "missing":
        data["artifacts"].remove(first)
    elif mutation == "members":
        first["archive_members"] = [1]
    path = tmp_path / "resources/dependency_sources.json"
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(
        "rclone_manager.infrastructure.manifest.files", lambda name: tmp_path
    )
    with pytest.raises(OperationError) as failure:
        approved_artifacts()
    assert failure.value.issue == Issue.HASH
