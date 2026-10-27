"""Maintenance consent, ownership, interrupted journal and exact rollback guards."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from btclone.application.dependency_maintenance import DependencyMaintenance
from btclone.domain.installation import Dependency, InstallRecord, Offer
from btclone.domain.models import Assessment, OperationError, State
from btclone.infrastructure.maintenance_store import MaintenanceRecord, MaintenanceStore
from btclone.infrastructure.manifest import approved_artifacts


@pytest.fixture
def maintenance(workspace):
    backend, preferences, configurations = MagicMock(), MagicMock(), MagicMock()
    configurations.repository.directory = workspace
    old = Assessment(
        State.READY,
        path=str(workspace / "programs/rclone/1.75.1/rclone.exe"),
        version="1.75.1",
        sha256="a" * 64,
    )
    preferences.settings.selected = old
    backend.probe.rclone.return_value = old
    backend.files.destination.side_effect = lambda version: (
        workspace / "programs/rclone" / version
    )
    backend.store.records.return_value = (
        InstallRecord(Dependency.RCLONE, "1.75.1", old.path, "app_assisted", "b" * 64),
    )
    artifact = approved_artifacts()[Dependency.RCLONE]
    backend.offer.return_value = Offer(
        artifact, str(backend.files.destination(artifact.version) / "rclone.exe")
    )
    return DependencyMaintenance(backend, preferences, configurations)


@pytest.mark.parametrize(
    "fault", ["missing", "external", "path", "not-new", "changed", "invalid", "pending"]
)
def test_review_ownership_and_pending_faults(maintenance, fault):
    service = maintenance
    if fault == "missing":
        service.preferences.settings.selected = None
    elif fault == "external":
        service.backend.store.records.return_value = ()
    elif fault == "path":
        service.backend.files.destination.side_effect = lambda version: Path(
            r"C:\other"
        )
    elif fault == "not-new":
        service.backend.offer.return_value = replace(
            service.backend.offer.return_value,
            artifact=replace(
                service.backend.offer.return_value.artifact, version="1.75.1"
            ),
        )
    elif fault in {"changed", "invalid"}:
        service.backend.probe.rclone.return_value = replace(
            service.preferences.settings.selected,
            sha256="c" * 64,
            state=State.INVALID if fault == "invalid" else State.READY,
        )
    else:
        service.store.save(MaintenanceRecord(service.preferences.settings.selected))
    with pytest.raises(OperationError):
        service.review()
    service.backend.install.assert_not_called()


def test_review_has_no_installation_or_selection_side_effect(maintenance):
    offer = maintenance.review()
    assert offer.selected == maintenance.preferences.settings.selected
    assert offer.previous.ownership == "app_assisted"
    assert offer.offer.artifact.version == "1.75.2"
    assert maintenance.store.load() is None
    maintenance.preferences.select.assert_not_called()


def test_rollback_consent_missing_unowned_and_changed_selection(maintenance):
    service = maintenance
    with pytest.raises(OperationError, match="cancelled"):
        service.rollback()
    with pytest.raises(OperationError, match="missing"):
        service.rollback(confirmed=True)
    before = service.preferences.settings.selected
    service.store.save(
        MaintenanceRecord(replace(before, path=r"C:\external\rclone.exe"))
    )
    with pytest.raises(OperationError, match="changed"):
        service.rollback(confirmed=True)
    service.store.save(MaintenanceRecord(before))
    service.preferences.settings.selected = replace(
        before, path=r"C:\different\rclone.exe"
    )
    with pytest.raises(OperationError, match="changed"):
        service.rollback(confirmed=True)
    service.preferences.select.assert_not_called()


@pytest.mark.parametrize(
    "fault",
    [
        "version",
        "identity",
        "json",
        "stage",
        "path",
        "hash",
        "missing",
        "oversized",
        "list",
        "null-before",
        "version-escape",
        "incomplete-switch",
    ],
)
def test_maintenance_corruption_retained(maintenance, fault):
    store = maintenance.store
    store.save(MaintenanceRecord(maintenance.preferences.settings.selected))
    with closing(sqlite3.connect(store.path)) as db, db:
        raw = json.loads(db.execute("SELECT value FROM maintenance").fetchone()[0])
        if fault == "version":
            db.execute("PRAGMA user_version=99")
        elif fault == "identity":
            db.execute("PRAGMA application_id=1")
        else:
            if fault == "stage":
                raw["stage"] = "unknown"
            elif fault == "path":
                raw["before"]["path"] = "relative"
            elif fault == "hash":
                raw["before"]["sha256"] = "INVALID"
            elif fault == "missing":
                del raw["before"]
            elif fault == "null-before":
                raw["before"] = None
            elif fault == "version-escape":
                raw["before"]["version"] = "../../external"
            elif fault == "incomplete-switch":
                raw["stage"] = "switched"
            db.execute(
                "UPDATE maintenance SET value=?",
                (
                    "invalid"
                    if fault == "json"
                    else "x" * 65537
                    if fault == "oversized"
                    else "[]"
                    if fault == "list"
                    else json.dumps(raw),
                ),
            )
    original = store.path.read_bytes()
    with pytest.raises(OperationError):
        MaintenanceStore(store.path.parent) if fault in {
            "version",
            "identity",
        } else store.load()
    assert store.path.read_bytes() == original


def test_update_declines_changed_offer_before_intent(maintenance):
    original = maintenance.review()
    with pytest.raises(OperationError, match="changed"):
        maintenance.update(
            replace(
                original, offer=replace(original.offer, destination=r"C:\other.exe")
            ),
            lambda _: None,
        )
    assert maintenance.store.load() is None
    maintenance.backend.install.assert_not_called()


def test_oversized_maintenance_record_does_not_replace_existing_intent(maintenance):
    before = maintenance.preferences.settings.selected
    original = MaintenanceRecord(before)
    maintenance.store.save(original)
    with pytest.raises(OperationError, match="state_storage"):
        maintenance.store.save(MaintenanceRecord(replace(before, identity="x" * 65536)))
    assert maintenance.store.load() == original


@pytest.mark.parametrize("fault", ["capability", "default", "revision"])
def test_candidate_compatibility_fault_keeps_selected_binary(
    maintenance, monkeypatch, fault
):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from btclone.domain.configuration import ConfigSourceMode, LaunchContext

    service = maintenance
    assessment = service.preferences.settings.selected
    binding = SimpleNamespace(
        path=r"C:\config\active.conf",
        cwd="C:\\",
        source=ConfigSourceMode.RCLONE_DEFAULT,
        observation=object(),
    )
    service.configurations.verified_active.return_value = binding
    service.configurations.context.return_value = LaunchContext(
        assessment.path, assessment.sha256, binding
    )
    monkeypatch.setattr(
        "btclone.application.dependency_maintenance.executable_lease",
        lambda *args: nullcontext(Path(assessment.path)),
    )
    monkeypatch.setattr(
        "btclone.application.dependency_maintenance.run_probe",
        lambda *args, **kwargs: (
            b"unsupported"
            if fault == "capability"
            else b"--vfs-cache-mode --rc-htpasswd --ignore-existing"
        ),
    )
    locator = MagicMock()
    locator.return_value.discover.return_value = Path(
        r"C:\other.conf" if fault == "default" else binding.path
    )
    monkeypatch.setattr(
        "btclone.application.dependency_maintenance.ConfigLocator", locator
    )
    rc = MagicMock()
    monkeypatch.setattr(
        "btclone.application.dependency_maintenance.ConfigController", rc
    )
    monkeypatch.setattr(
        "btclone.application.dependency_maintenance.observe", lambda *args: object()
    )
    with pytest.raises(OperationError):
        service.compatible(assessment)
    service.preferences.select.assert_not_called()


def test_changed_selection_readback_compensates_only_preferences(
    maintenance, monkeypatch
):
    from contextlib import nullcontext

    from btclone.domain.models import Settings

    old = maintenance.preferences.settings.selected
    maintenance.preferences.settings = Settings(selected=old)
    monkeypatch.setattr(maintenance, "compatible", lambda _: None)
    monkeypatch.setattr(
        "btclone.application.dependency_maintenance.executable_lease",
        lambda *args: nullcontext(Path(old.path)),
    )
    maintenance.preferences.select.return_value = replace(old, sha256="f" * 64)
    with pytest.raises(OperationError, match="changed"):
        maintenance.select(old)
    compensation = maintenance.preferences.store.save.call_args.args[0]
    assert compensation.selected == old
    assert maintenance.store.load() is None
