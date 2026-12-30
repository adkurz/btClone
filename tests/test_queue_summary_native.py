"""Batch notifications for queued transfers that fail before the first poll."""

import re
from dataclasses import replace
from unittest.mock import Mock

import pytest
import wx
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, NotificationMode
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES[:1])
def test_start_failure_and_success_warn_once_in_errors_mode(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner = state.owner
    destination = state.root / "copied"

    def setup():
        service = TransferService(state.config)
        binding = state.config.verified_active()
        (state.backend / "data.txt").write_bytes(b"queue")
        source_path = Endpoint(str(state.backend))
        invalid = replace(
            TransferProfile.new(
                binding.config_id,
                "too long",
                source_path,
                Endpoint(str(state.root / "old")),
            ),
            includes=tuple(f"test{i}" + "x" * 500 for i in range(72)),
        )
        valid = TransferProfile.new(
            binding.config_id, "copy", source_path, Endpoint(str(destination))
        )
        service.save(invalid)
        service.save(valid)
        service.queue.add_profiles((invalid, valid), binding)
        return service, Scheduler(service)

    service, scheduler = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service, scheduler)
    assert owner.service.settings.notifications == NotificationMode.ERRORS
    balloon = Mock()
    monkeypatch.setattr(owner.desktop.tray, "installed", True)
    monkeypatch.setattr(owner.desktop.tray, "ShowBalloon", balloon)
    ui.reload()
    pump(
        state.app,
        lambda: (
            ui.loaded
            and not owner.busy
            and len(ui.history_view.runs) == 2
            and not owner.frame.transfer_queue.rows
        ),
        timeout=35,
    )
    success, failure = ui.history_view.runs
    assert success.state == TransferState.SUCCEEDED
    assert failure.issue == Issue.COMMAND_TOO_LONG
    assert (destination / "data.txt").read_bytes() == b"queue"
    assert not state.errors
    balloon.assert_called_once()
    assert balloon.call_args.kwargs["flags"] == wx.ICON_WARNING
    assert re.findall(r"\d+", balloon.call_args.args[1]) == ["1", "1", "0"]
