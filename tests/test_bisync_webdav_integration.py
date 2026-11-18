"""Retargeting WebDAV cannot carry old deletions into another Bisync tree."""

from dataclasses import replace
from datetime import timedelta

import pytest
from remote_workflow_servers import writable_webdav
from test_crypt_remotes_integration import ready, selected
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.bisync import BisyncOptions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.scheduling import Schedule, ScheduleState
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.config_runtime import command


def retained_listings(directory):
    result = {path.name: path.read_bytes() for path in directory.glob("*.lst")}
    assert len(result) == 2
    return result


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source_mode", list(ConfigSourceMode))
def test_webdav_url_change_reaches_rclone_bisync(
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

        initialized = service.start(profile.profile_id, bisync_resync="default")
        assert initialized.state == TransferState.RUNNING
        assert wait(service).state == TransferState.SUCCEEDED
        service = TransferService(config)
        assert (old / "keep.txt").read_bytes() == b"must survive the URL change"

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
        run = scheduler.tick(NOW + timedelta(hours=2))
        assert run is not None and not run.preview and not run.bisync_resync
        finished = wait(service)
        assert finished.exit_code is not None
        scheduler.advance(finished)
        assert (old / "keep.txt").read_bytes() == b"must survive the URL change"
