"""Support export canaries across protection modes; no raw file copying."""

import json
import zipfile
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    Observation,
)
from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.domain.mounts import MountObservation, WriteStatus
from btclone.infrastructure.activity import activity_logger, history, record
from btclone.infrastructure.diagnostics import (
    count,
    export_bundle,
    report,
    timestamp,
    version_text,
)
from btclone.infrastructure.paths import prepare_directory


@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_bundle_excludes_names_paths_content_credentials_and_raw_fields(
    workspace, mode
):
    prepare_directory(workspace)
    canary = "do-not-export-secret-canary"
    for name in ("external.conf", "backup.conf", "rc-auth", "cache.bin"):
        (workspace / name).write_text(canary)
    path = str(workspace / (canary + ".conf"))
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(workspace),
        Observation(path, path, "a" * 64, canary, mode, True, True),
    )
    view = ConfigView(binding, ConfigState.READY)
    selected = Assessment(State.READY, path=canary, version=canary, identity=canary)
    observation = MountObservation(
        canary, target=canary, checked_at=canary, writes=WriteStatus(1, None, 2, 3)
    )
    (workspace / "activity.jsonl.2").write_text(
        json.dumps(
            {
                "time": datetime.now(UTC).isoformat(),
                "code": "login",
                "issue": "none",
                "secret": canary,
            }
        )
        + "\n"
    )
    (workspace / "activity.jsonl.1").write_text(
        json.dumps(
            {"time": datetime.now(UTC).isoformat(), "code": canary, "issue": "none"}
        )
        + "\n"
    )
    logger = activity_logger(workspace)
    try:
        record(logger, "startup")
        record(logger, "mount_attention", Issue.MOUNT_WRITES)
        destination = workspace / "support.zip"
        assert (
            export_bundle(destination, workspace, selected, None, view, (observation,))
            == destination
        )
        with zipfile.ZipFile(destination) as archive:
            assert set(archive.namelist()) == {"support.json", "activity.json"}
            assert all(
                canary not in archive.read(name).decode() for name in archive.namelist()
            )
            data = json.loads(archive.read("support.json"))
            assert data["configuration"]["protection"] == mode.value
            assert data["mounts"][0]["queued"] == 1
            assert data["mounts"][0]["uploading"] is None
            assert len(json.loads(archive.read("activity.json"))) == 3
        original = destination.read_bytes()
        with pytest.raises(OperationError) as error:
            export_bundle(destination, workspace, selected, None, view, ())
        assert error.value.issue == Issue.DIAGNOSTICS
        assert destination.read_bytes() == original
    finally:
        for handler in logger.handlers:
            handler.close()


def test_safe_report_values_and_rotated_history(workspace):
    prepare_directory(workspace)
    assert version_text("1.75.2") == "1.75.2"
    assert version_text("secret") == "unknown"
    assert count(-1) is None and count(True) is None and count(2**64) is None
    assert count(0) == 0
    assert timestamp("2026-10-20T10:00:00+02:00") == "2026-10-20T08:00:00+00:00"
    assert timestamp("2026-10-20T10:00:00") is None
    assert timestamp("secret-canary") is None
    view = ConfigView(None, ConfigState.MISSING)
    selected = Assessment(State.READY, version="1.75.2")
    payload = report(selected, selected, view, ())
    assert payload["rclone"]["version"] == "1.75.2"
    (workspace / "activity.jsonl").write_text(
        "\n".join(
            json.dumps(item)
            for item in [
                [],
                {},
                {"time": "2026-10-20T00:00:00", "code": "startup", "issue": "none"},
                {"time": "2026-10-20T00:00:00Z", "code": "startup", "issue": "bad"},
            ]
        )
    )
    assert history(workspace) == ()
    with pytest.raises(OperationError):
        export_bundle(workspace / "rejected.conf", workspace, None, None, view, ())
    assert not (workspace / "rejected.conf").exists()
