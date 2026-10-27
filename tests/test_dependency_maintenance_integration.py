"""Actual reviewed archive install/update, API probing, selection and rollback."""

import shutil
from pathlib import Path

import pytest
from test_installations import setup
from test_phase5_remotes import ready

from btclone.application.dependency_maintenance import DependencyMaintenance
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.installation import Dependency
from btclone.domain.models import OperationError
from btclone.infrastructure.settings import SqliteSettings


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_actual_side_by_side_update_and_guarded_rollback(
    configs, monkeypatch, reviewed_rclone, reviewed_previous_rclone, mode
):
    config, _, root = ready(configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch)
    backend, probe, store = setup(root / "maintenance-state")
    current_artifact = backend.artifacts[Dependency.RCLONE]
    previous_artifact, previous_zip = reviewed_previous_rclone
    backend.artifacts[Dependency.RCLONE] = previous_artifact
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda artifact, target, progress: shutil.copyfile(previous_zip, target),
    )
    previous = backend.install(backend.offer(Dependency.RCLONE), lambda _: None)
    previous_bytes = Path(previous.assessment.path).read_bytes()
    preferences = PreferencesService(SqliteSettings(config.repository.directory), probe)
    preferences.select(previous.assessment.path)
    config.executable = preferences.settings.selected
    config.reload(startup=True)
    before = config.repository.active()
    config_bytes = Path(before.path).read_bytes()
    backend.artifacts[Dependency.RCLONE] = current_artifact
    probe.paths = (previous.assessment.path,)
    monkeypatch.setattr(
        backend.downloader,
        "download",
        lambda artifact, target, progress: shutil.copyfile(reviewed_rclone, target),
    )
    service = DependencyMaintenance(backend, preferences, config)
    offer = service.review()
    updated = service.update(offer, lambda _: None)
    assert updated.version == current_artifact.version
    assert Path(updated.path) != Path(previous.assessment.path)
    assert preferences.settings.selected.sha256 == updated.sha256
    assert service.store.load().stage == "switched"
    assert Path(before.path).read_bytes() == config_bytes
    assert config.repository.active() == before
    assert Path(previous.assessment.path).read_bytes() == previous_bytes
    restored = service.rollback(confirmed=True)
    assert restored.path == previous.assessment.path
    assert preferences.settings.selected.sha256 == previous.assessment.sha256
    assert service.store.load().stage == "rolled_back"
    assert Path(updated.path).is_file()
    assert store.records()[0].version == current_artifact.version
    # A changed rollback binary cannot become selected, even after restart.
    new_service = DependencyMaintenance(backend, preferences, config)
    with Path(previous.assessment.path).open("ab") as changed:
        changed.write(b"changed after review")
    with pytest.raises(OperationError, match="changed"):
        new_service.rollback(confirmed=True)
    assert preferences.settings.selected.sha256 == previous.assessment.sha256
