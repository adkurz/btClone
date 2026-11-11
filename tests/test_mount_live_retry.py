"""Queued live-health actions cannot become unreviewed launches after exit/stop."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from btclone.application.mount_supervision import MountSupervisor
from btclone.domain.models import Issue
from btclone.domain.mount_recovery import RecoveryPolicy
from btclone.domain.mounts import MountObservation
from btclone.ui.mount_controller import MountController


@pytest.mark.parametrize("retained", [False, True])
def test_stale_live_retry_cannot_launch_or_replay(retained):
    identity = str(uuid4())
    profile = SimpleNamespace(profile_id=identity)
    service = MagicMock()
    service.processes = {}
    service.store.previous.return_value = ("Z:", "C:/owned-cache") if retained else None
    supervisor = MountSupervisor.__new__(MountSupervisor)
    supervisor.service = service
    supervisor.store = MagicMock()
    supervisor.store.read.return_value = RecoveryPolicy(
        desired=retained, automatic=True, attempts=4, due=100
    )
    supervisor.authorized = {}
    supervisor.monotonic_due = {}
    service.supervisor = supervisor
    queued = []
    ui = SimpleNamespace(
        service=service,
        availability=lambda _: {"resolve": True},
        view=SimpleNamespace(
            observations={identity: MountObservation(identity, pid=123, issue=Issue.RC)}
        ),
        owner=SimpleNamespace(submit=lambda work, complete, code: queued.append(work)),
        completed=MagicMock(),
    )
    MountController.retry_live(ui, profile)
    assert len(queued) == 1
    queued[0]()
    service.start.assert_not_called()
    service.inspect.assert_called_once_with(identity)
    policy = supervisor.store.write.call_args.args[1]
    assert (
        policy.desired == retained
        and policy.attempts == 0
        and not policy.automatic
        and policy.due == 0
    )
