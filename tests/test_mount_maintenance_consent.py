"""Queued protection changes cannot infer permission to stop new workloads."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.configuration import ConfigProtectionMode, ConfigState, ConfigView
from btclone.domain.models import OperationError
from btclone.ui.config_operations import ConfigurationOperations


@pytest.mark.parametrize("appeared", [False, True])
def test_workload_appearing_after_dialog_requires_stop_consent(appeared):
    service = MagicMock()
    service.active.return_value = False
    service.processes = {}
    mounts = SimpleNamespace(service=service, start_failed=MagicMock())
    queued = []
    owner = SimpleNamespace(
        mounts=mounts, submit=lambda work, complete, code, **kw: queued.append(work)
    )
    parent = SimpleNamespace(
        shared_confirmation=lambda title: True, plaintext_consent=lambda: True
    )
    operations = ConfigurationOperations.__new__(ConfigurationOperations)
    operations.owner, operations.parent = owner, parent
    operations.view = MagicMock()
    operations._ = lambda text: text
    operations.transactions = MagicMock()
    view = ConfigView(None, ConfigState.READY)
    operations.transactions.change_protection.return_value = view
    operations.change(ConfigProtectionMode.PLAINTEXT)
    assert len(queued) == 1
    if appeared:
        service.processes["new-mount"] = object()
        with pytest.raises(OperationError, match="mount_busy"):
            queued[0]()
        operations.transactions.change_protection.assert_not_called()
    else:
        assert queued[0]() == view
        operations.transactions.change_protection.assert_called_once_with(
            ConfigProtectionMode.PLAINTEXT, None
        )
    service.stop.assert_not_called()
    service.supervisor.pause.assert_not_called()
