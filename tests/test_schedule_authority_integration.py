"""Configure an enabled schedule against disposable rclone endpoints."""

from dataclasses import replace

from test_crypt_remotes_integration import ready, selected
from test_scheduling import NOW

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.scheduling import Schedule, ScheduleState
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
)
from btclone.infrastructure.config_runtime import command


def setup(configs, monkeypatch, source, mode):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    src, approved, other = (root / name for name in ("src", "approved", "other"))
    for path in (src, approved / "active", other / "active"):
        path.mkdir(parents=True)
    (src / "payload.txt").write_bytes(b"approved payload")
    (other / "active" / "valuable.txt").write_bytes(b"must remain untouched")
    remotes.begin("disk", "local", {})
    remotes.begin("leaf", "alias", {"remote": f"disk:{approved}"})
    remotes.begin("target", "alias", {"remote": "leaf:"})
    binding = config.verified_active()
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            binding.config_id,
            "approved sync",
            Endpoint(str(src)),
            Endpoint("active", selected(remotes, "target").remote_id),
        ),
        kind=TransferKind.SYNC,
    )
    service.save(profile)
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
    return scheduler, service, remotes, config, src, approved, other


def retarget(remotes, config, other, change):
    if change == "manager":
        remotes.begin(
            "leaf", "alias", {"remote": f"disk:{other}"}, selected(remotes, "leaf")
        )
    else:
        command(
            config.context(config.verified_active()),
            ("config", "update", "leaf", "remote", f"disk:{other}"),
            config.cancel,
        )
        config.reload()
