"""Real previews retain readable file paths without changing either data tree."""

from pathlib import Path

import pytest
from test_bisync_integration import configured, execute
from test_transfers_integration import wait

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure.bisync_runtime import BisyncPreview, baseline


def files(root):
    return {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_bisync_report_shows_new_changed_deleted_and_long_paths(
    configs, monkeypatch, source, mode
):
    service, profile, first, second, _ = configured(configs, monkeypatch, source, mode)
    config_path = Path(service.configurations.verified_active().path)
    original_config = config_path.read_bytes()
    for i in range(8):
        (first / f"file-{i}.txt").write_bytes(b"baseline")
    execute(service, profile, resync="default")
    (first / "file-0.txt").write_bytes(b"replacement from Path1")
    (second / "file-1.txt").write_bytes(b"replacement from Path2")
    (first / "file-2.txt").unlink()
    (second / "file-3.txt").unlink()
    (first / "nested").mkdir()
    path1 = "nested/Müller's ausführlicher Dateiname_2026-11-01.txt"
    path2 = "another_very_long_file_name_from_Path2.txt"
    (first / path1).write_bytes(b"new on Path1")
    (second / path2).write_bytes(b"new on Path2")
    before = files(first), files(second)

    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    report = service.preview_catalog
    assert isinstance(report, BisyncPreview) and report.complete
    for path in ("file-0.txt", "file-1.txt", "file-2.txt", "file-3.txt", path1, path2):
        assert path in report.text
    assert "Skipped copy" in report.text and "Skipped delete" in report.text
    assert report.directory is not None
    assert baseline(report.directory) == report.baseline
    assert (files(first), files(second)) == before
    assert config_path.read_bytes() == original_config
    assert not review.diagnostics

    service.revoke_review(review.run_id)
    assert service.review is None and report.text and not report.closed
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, confirmed=True)
    assert not service.active() and (files(first), files(second)) == before
    service.discard_preview()
    assert not report.text and report.closed
    assert (files(first), files(second)) == before
