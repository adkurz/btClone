"""Real recovery previews must preserve and review the retained backup pair."""

from dataclasses import replace
from pathlib import Path
from shutil import copy2

import pytest
from test_bisync_integration import configured, execute
from test_transfers_integration import wait

from btclone.domain.bisync import BisyncOptions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure.bisync_runtime import baseline, work_directory


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_recover_preview_preserves_backups_and_runs_without_resync(
    configs, monkeypatch, source, mode
):
    service, profile, first, second, _ = configured(configs, monkeypatch, source, mode)
    for number in range(4):
        (first / f"stable-{number}.txt").write_bytes(b"baseline")
    initial = execute(service, profile, resync="default")
    work = work_directory(
        service.configurations.repository.directory,
        initial,
        initial.source,
        initial.destination,
        local_roots=(str(first.resolve()), str(second.resolve())),
    )
    for listing in work.glob("*.lst"):
        copy2(listing, Path(str(listing) + "-old"))
        listing.unlink()
    retained = baseline(work)
    (first / "new-on-one.txt").write_bytes(b"new on path one")
    (second / "new-on-two.txt").write_bytes(b"new on path two")
    profile = replace(profile, bisync=BisyncOptions(recover=True))
    service.save(profile)
    for attempt in range(2):
        service.preview(profile.profile_id)
        review = wait(service)
        assert review.state == TransferState.REVIEW, review
        assert not review.bisync_resync
        assert baseline(work) == retained
        assert not (first / "new-on-two.txt").exists()
        assert not (second / "new-on-one.txt").exists()
        if attempt == 0:
            service.revoke_review(review.run_id)
    backup = next(work.glob("*.lst-old"))
    original = backup.read_bytes()
    backup.write_bytes(original + b"\n")
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, confirmed=True)
    assert not service.active() and service.review is None
    assert not (first / "new-on-two.txt").exists()
    assert not (second / "new-on-one.txt").exists()
    backup.write_bytes(original)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    service.execute(review.run_id, confirmed=True)
    completed = wait(service)
    assert completed.state == TransferState.SUCCEEDED, completed
    assert not completed.bisync_resync
    assert len(list(work.glob("*.lst"))) == 2
    assert (first / "new-on-two.txt").read_bytes() == b"new on path two"
    assert (second / "new-on-one.txt").read_bytes() == b"new on path one"


@pytest.mark.integration
@pytest.mark.parametrize(
    "condition",
    ["missing", "corrupt", "not-enabled", "one-current", "changed-during-copy"],
)
def test_recovery_preview_requires_valid_opted_in_backup_pair(
    configs, monkeypatch, condition
):
    service, profile, first, second, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    for number in range(4):
        (first / f"stable-{number}.txt").write_bytes(b"baseline")
    initial = execute(service, profile, resync="default")
    work = work_directory(
        service.configurations.repository.directory,
        initial,
        initial.source,
        initial.destination,
        local_roots=(str(first.resolve()), str(second.resolve())),
    )
    listings = sorted(work.glob("*.lst"))
    for index, listing in enumerate(listings):
        copy2(listing, Path(str(listing) + "-old"))
        if condition != "one-current" or index == 0:
            listing.unlink()
    backup = next(work.glob("*.lst-old"))
    if condition == "missing":
        backup.unlink()
    elif condition == "corrupt":
        backup.write_bytes(b"invalid listing")
    retained = baseline(work)
    profile = replace(profile, bisync=BisyncOptions(recover=condition != "not-enabled"))
    service.save(profile)
    (first / "pending.txt").write_bytes(b"must wait for approval")
    if condition == "changed-during-copy":
        from btclone.infrastructure import transfer_process

        original_copy = transfer_process.recovery_copies

        def changed(directory, cancel):
            original_copy(directory, cancel)
            backup.write_bytes(backup.read_bytes() + b"\n")

        monkeypatch.setattr(transfer_process, "recovery_copies", changed)
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.preview(profile.profile_id)
        assert not service.active() and service.review is None
        assert not (second / "pending.txt").exists()
        assert not list(work.glob("*.lst"))
        return
    service.preview(profile.profile_id)
    result = wait(service)
    assert result.state == (
        TransferState.REVIEW if condition == "one-current" else TransferState.FAILED
    ), result
    assert baseline(work) == retained
    assert not (second / "pending.txt").exists()
    assert bool(service.review) == (condition == "one-current")
