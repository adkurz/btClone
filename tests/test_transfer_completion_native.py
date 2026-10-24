"""Real config writes at preview completion cannot strand the native status."""

import threading

import pytest
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_live_configuration import token
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfers_panel import state_text


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
def test_real_preview_config_change_renders_failure_and_allows_fresh_retry(
    native_mount, monkeypatch
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)
    state.mounts.transfer_workloads = service.active
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.transfers))
    ui.next_poll = float("inf")
    errors = []
    monkeypatch.setattr(
        "btclone.ui.transfer_history.show_error", lambda *args: errors.append(args)
    )

    def save_profile():
        binding = state.config.repository.active()
        p = TransferProfile.new(
            binding.config_id,
            "empty preview",
            Endpoint(str(state.backend)),
            Endpoint(str(state.root / "empty-destination")),
        )
        service.save(p)
        return binding

    original_binding = state.read_on_worker(save_profile)
    ui.reload()
    pump(app, lambda: not owner.busy and ui.loaded)
    frame.transfers.table.Select(0)
    frame.transfers.table.SetFocus()
    app.Yield()
    original_inspect = TransferProcess.inspect
    changes = []
    gui_thread = threading.get_ident()

    def inspect(process):
        result = original_inspect(process)
        if result.state == TransferState.REVIEW and not changes:
            assert threading.get_ident() != gui_thread
            # Use real rclone to update the same-mode file, as token renewal can
            # do during a dry-run. No production state or live account is used.
            command(
                state.config.context(original_binding),
                (
                    "config",
                    "update",
                    "disk",
                    "token",
                    token(access_token="renewed-canary"),
                ),
                state.config.cancel,
            )
            changes.append(True)
        return result

    monkeypatch.setattr(TransferProcess, "inspect", inspect)
    reviews = []
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.confirm_transfer",
        lambda *args: reviews.append(args[2]) or False,
    )
    ui.start()
    pump(
        app,
        lambda: (
            not owner.busy and ui.current is not None and not ui.current.state.active
        ),
    )
    ui.next_poll = float("inf")
    failed = ui.current
    assert changes == [True]
    assert (
        failed.state == TransferState.FAILED and failed.issue == Issue.CONFIG_CONFLICT
    )
    assert failed.preview and failed.exit_code == 0 and failed.finished_at
    assert not service.active() and service.review is None and not ui.review_id
    assert frame.transfers.runs[0] == failed
    caption = state_text(TransferState.FAILED, ui._)
    assert frame.transfers.table.GetItemText(0, 2) == caption
    assert frame.transfers.history.GetItemText(0, 1) == caption
    assert ui.view.status.text.startswith(caption)
    assert not reviews and ui.preview_dialog is None
    assert len(errors) == 1 and errors[0][1] == ui._("Preview failed")
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
    assert "transfer_preview" not in frame.actions
    assert owner.remotes.ready and not state.errors
    refreshed = state.read_on_worker(state.config.repository.active)
    assert refreshed.config_id == original_binding.config_id
    assert refreshed.observation != original_binding.observation
    assert refreshed.observation.protection == original_binding.observation.protection

    def reject_old_review():
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(failed.run_id, confirmed=True)

    state.read_on_worker(reject_old_review)
    ui.start()
    pump(
        app,
        lambda: (
            not owner.busy
            and ui.current is not None
            and ui.current.state == TransferState.REVIEW
        ),
    )
    ui.next_poll = float("inf")
    assert ui.current.run_id != failed.run_id and not ui.review_id
    assert len(reviews) == 1
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
    assert len(frame.transfers.runs) == 2 and not state.errors
    assert not state.read_on_worker(lambda: (state.root / "empty-destination").exists())
