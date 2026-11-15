"""Retargeting WebDAV cannot carry old deletions into another Bisync tree."""

from dataclasses import replace
from datetime import timedelta

import pytest
from remote_workflow_servers import writable_webdav
from test_bisync_integration import execute
from test_crypt_remotes_integration import ready, selected
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.bisync import BisyncOptions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, Schedule, ScheduleState
from btclone.domain.transfers import (
    Endpoint,
    TransferDiagnosticKind,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.bisync_runtime import BisyncPreview, work_directory
from btclone.infrastructure.config_runtime import command


def retained_listings(directory):
    result = {path.name: path.read_bytes() for path in directory.glob("*.lst")}
    assert len(result) == 2
    return result


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source_mode", list(ConfigSourceMode))
def test_webdav_url_change_requires_a_new_bisync_baseline(
    configs, monkeypatch, source_mode, mode
):
    config, remotes, root = ready(configs, mode, source_mode, monkeypatch)
    old, new, local = root / "dav" / "old", root / "dav" / "new", root / "local"
    for directory in (old, new, local):
        directory.mkdir(parents=True)
        (directory / "regular.txt").write_bytes(b"common data")
        (directory / "second.txt").write_bytes(b"more common data")
        if directory != new:
            (directory / "keep.txt").write_bytes(b"must survive the URL change")

    with writable_webdav(old.parent) as options:
        remotes.begin("dav", "webdav", dict(options, url=options["url"] + "old/"))
        remotes.begin("source-alias", "alias", {"remote": "dav:"})
        alias_id = selected(remotes, "source-alias").remote_id
        binding = config.verified_active()
        profile = replace(
            TransferProfile.new(
                binding.config_id,
                "WebDAV Bisync",
                Endpoint("", alias_id),
                Endpoint(str(local)),
            ),
            kind=TransferKind.BISYNC,
            bisync=BisyncOptions(compare="size"),
        )
        service = TransferService(config)
        service.save(profile)

        # Put real listings in the pre-upgrade scope. There is no reliable
        # location evidence in that scope, even when the URL has not changed.
        preview = service.preview(profile.profile_id)
        assert wait(service).state == TransferState.FAILED
        legacy = work_directory(
            config.repository.directory,
            preview,
            "source-alias:",
            str(local),
            data_roots=(str(local.resolve()),),
        )
        command(
            config.context(binding),
            (
                "bisync",
                "source-alias:",
                str(local),
                "--resync",
                "--compare",
                "size",
                "--workdir",
                str(legacy),
            ),
            config.cancel,
        )
        original_legacy = retained_listings(legacy)
        service.preview(profile.profile_id)
        legacy_check = wait(service)
        assert legacy_check.state == TransferState.FAILED
        assert service.review is None
        assert any(
            diagnostic.kind == TransferDiagnosticKind.BISYNC_RESYNC
            for diagnostic in legacy_check.diagnostics
        )

        execute(service, profile, resync="default")
        # Restart and verify normal previews use the new durable scope.
        service = TransferService(config)
        service.preview(profile.profile_id)
        review = wait(service)
        assert review.state == TransferState.REVIEW
        catalog = service.preview_catalog
        assert isinstance(catalog, BisyncPreview) and catalog.directory is not None
        old_work = catalog.directory
        assert old_work != legacy
        original_old = retained_listings(old_work)
        service.revoke_review(review.run_id)

        scheduler = Scheduler(service)
        schedule = Schedule(
            profile,
            binding.source,
            binding.path,
            binding.cwd,
            binding.location_context,
            automatic_run=True,
            state=ScheduleState.ENABLED,
        )
        scheduler.save(schedule, NOW)
        command(
            config.context(config.verified_active()),
            ("config", "update", "dav", "url", options["url"] + "new/"),
            config.cancel,
        )
        config.reload()
        assert selected(remotes, "source-alias").remote_id == alias_id
        with pytest.raises(OperationError, match=Issue.SCHEDULE_CHANGED):
            scheduler.tick(NOW + timedelta(hours=2))

        scheduler.save(schedule, NOW + timedelta(hours=2))
        assert scheduler.tick(NOW + timedelta(hours=4))
        failed = wait(service)
        assert failed.preview and not failed.bisync_resync
        assert failed.state == TransferState.FAILED and service.review is None
        assert any(
            diagnostic.kind == TransferDiagnosticKind.BISYNC_RESYNC
            for diagnostic in failed.diagnostics
        )
        scheduler.advance(failed)
        assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
        assert scheduler.store.history()[0].state == OccurrenceState.FAILED
        assert (local / "keep.txt").read_bytes() == (old / "keep.txt").read_bytes()
        assert not (new / "keep.txt").exists()

        execute(service, profile, resync="default")
        assert (new / "keep.txt").read_bytes() == (local / "keep.txt").read_bytes()
        (new / "fresh.txt").write_bytes(b"new data on the selected remote")
        scheduler.save(schedule, NOW + timedelta(hours=4))
        assert scheduler.tick(NOW + timedelta(hours=6))
        assert scheduler.advance(wait(service))
        completed = wait(service)
        scheduler.advance(completed)
        assert (
            completed.state == TransferState.SUCCEEDED and not completed.bisync_resync
        )
        assert (local / "fresh.txt").read_bytes() == (new / "fresh.txt").read_bytes()
        assert not (old / "fresh.txt").exists()
        assert retained_listings(legacy) == original_legacy
        assert retained_listings(old_work) == original_old
