"""Real check-only previews cannot rename retained listings on failure."""

from dataclasses import replace

import pytest
from test_bisync_integration import configured, execute
from test_transfers_integration import wait

from btclone.domain.bisync import BisyncOptions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.transfers import TransferState
from btclone.infrastructure.bisync_runtime import baseline, work_directory


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_check_only_preview_preserves_valid_missing_and_mismatched_state(
    configs, monkeypatch, source, mode
):
    service, profile, first, second, _ = configured(configs, monkeypatch, source, mode)
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext preview accessed keyring"),
        )
    (first / "stable-0.txt").write_bytes(b"baseline")
    initial = execute(service, profile, resync="default")
    directory = service.configurations.repository.directory
    work = work_directory(
        directory,
        initial,
        initial.source,
        initial.destination,
        data_roots=(str(first.resolve()), str(second.resolve())),
    )
    profile = replace(profile, bisync=BisyncOptions(check_sync="only", recover=True))
    service.save(profile)

    retained = baseline(work)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    assert service.preview_catalog.directory == work
    assert service.preview_catalog.baseline == retained
    service.execute(review.run_id, confirmed=True)
    assert wait(service).state == TransferState.SUCCEEDED
    assert baseline(work) == retained

    listing = next(work.glob("*.path1.lst"))
    original = listing.read_bytes()
    for missing in (True, False):
        if missing:
            listing.unlink()
        else:
            assert b"stable-0.txt" in original
            listing.write_bytes(original.replace(b"stable-0.txt", b"different.txt"))
        before = {p.name: p.read_bytes() for p in work.iterdir()}
        service.preview(profile.profile_id)
        result = wait(service)
        assert result.state == TransferState.FAILED, result
        assert service.review is None
        assert {p.name: p.read_bytes() for p in work.iterdir()} == before
        assert not list((directory / "bisync-previews").iterdir())
    listing.write_bytes(original)

    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    listing.write_bytes(original + b"\n")
    started = service.execute(review.run_id, confirmed=True)
    assert started.state == TransferState.RUNNING
    completed = wait(service)
    assert completed.exit_code is not None
    assert completed.state == (
        TransferState.SUCCEEDED if completed.exit_code == 0 else TransferState.FAILED
    )
    assert not service.active() and service.review is None
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {
        "stable-0.txt": b"baseline"
    }
    assert {p.name: p.read_bytes() for p in second.iterdir()} == {
        "stable-0.txt": b"baseline"
    }
