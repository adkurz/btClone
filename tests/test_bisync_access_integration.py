"""Real rclone access checks fail closed until both sides have visible markers."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_bisync_integration import configured, execute
from test_transfers_integration import wait

from btclone.domain.bisync import BisyncOptions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.transfers import (
    TransferDiagnostic,
    TransferDiagnosticKind,
    TransferState,
)
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.ui.bisync_text import access_check_failure


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_access_initialization_requires_matching_unfiltered_markers(
    configs, monkeypatch, source, mode
):
    service, profile, first, second, _ = configured(configs, monkeypatch, source, mode)
    binding = service.configurations.verified_active()
    config_bytes = Path(binding.path).read_bytes()
    filename = "ACCESS_OK" if mode == ConfigProtectionMode.ENCRYPTED else "RCLONE_TEST"
    profile = replace(
        profile,
        bisync=BisyncOptions(
            check_access=True,
            check_filename=filename if filename != "RCLONE_TEST" else "",
        ),
    )
    service.save(profile)
    (first / "data.txt").write_bytes(b"must remain untouched until explicit Start")

    def failed_preview():
        service.preview(profile.profile_id, bisync_resync="default")
        failed = wait(service)
        assert failed.state == TransferState.FAILED, failed
        assert access_check_failure(failed, lambda s: s)
        assert service.review is None and not service.active()
        assert not (second / "data.txt").exists()
        assert not (second / filename).exists()
        assert Path(binding.path).read_bytes() == config_bytes
        assert service.profiles()[0].bisync.check_access
        return failed

    # No markers, then only Path1: resync cannot populate Path2 to pass the test.
    failed = failed_preview()
    assert (
        TransferDiagnostic(TransferDiagnosticKind.BISYNC_ACCESS) in failed.diagnostics
    )
    assert not (first / filename).exists()
    (first / filename).write_bytes(b"")
    failed = failed_preview()
    assert (
        TransferDiagnostic(TransferDiagnosticKind.BISYNC_ACCESS) in failed.diagnostics
    )

    # The same basename in a different directory must still fail.
    (second / "nested").mkdir()
    (second / "nested" / filename).write_bytes(b"")
    failed_preview()
    (second / "nested" / filename).unlink()
    (second / "nested").rmdir()
    (second / filename).write_bytes(b"")

    # Existing but filtered markers also fail; restore the saved original options.
    service.save(replace(profile, excludes=(filename,)))
    service.preview(profile.profile_id, bisync_resync="default")
    failed = wait(service)
    assert failed.state == TransferState.FAILED and service.review is None
    assert (
        TransferDiagnostic(TransferDiagnosticKind.BISYNC_ACCESS) in failed.diagnostics
    )
    service.save(profile)

    initial = execute(service, profile, resync="default")
    assert (second / "data.txt").read_bytes() == (first / "data.txt").read_bytes()
    assert initial.profile.bisync == profile.bisync

    # A later missing marker cannot authorize ordinary sync or recreate the file.
    (second / filename).unlink()
    service.preview(profile.profile_id)
    failed = wait(service)
    assert failed.state == TransferState.FAILED and service.review is None
    assert failed.bisync_resync == "" and access_check_failure(failed, lambda s: s)
    assert isinstance(service.preview_catalog, BisyncPreview)
    assert not service.preview_catalog.complete and not (second / filename).exists()
    assert Path(binding.path).read_bytes() == config_bytes
