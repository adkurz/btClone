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
from btclone.ui.transfer_text import run_state_text


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
@pytest.mark.parametrize("change", ["token", "path"])
def test_real_preview_reconciles_renewal_and_requires_review_for_changed_paths(
    native_mount, monkeypatch, change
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
        state.remotes.begin("input", "alias", {"remote": f"disk:{state.backend}"})
        source = next(row for row in service.remotes.list() if row.name == "input")
        binding = state.config.repository.active()
        p = TransferProfile.new(
            binding.config_id,
            "empty preview",
            Endpoint("", source.remote_id),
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
            if change == "path":
                other = state.root / "changed-source"
                other.mkdir()
                args = ("config", "update", "input", "remote", f"disk:{other}")
            else:
                args = (
                    "config",
                    "update",
                    "disk",
                    "token",
                    token(access_token="renewed-canary", expiry="2026-10-26T20:00:00Z"),
                )
            command(
                state.config.context(original_binding),
                args,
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
    finished = ui.current
    assert changes == [True]
    assert finished.state == (
        TransferState.REVIEW if change == "token" else TransferState.INTERRUPTED
    )
    assert finished.issue == (
        Issue.NONE if change == "token" else Issue.TRANSFER_REVIEW
    )
    assert finished.preview and finished.exit_code == 0 and finished.finished_at
    assert not service.active() and not ui.review_id
    # A compatible renewal can produce a review, but cancelling that review
    # releases its authority too. Incompatible changes never grant it at all.
    assert service.review is None
    assert frame.transfers.runs[0] == finished
    caption = run_state_text(finished, ui._)
    assert frame.transfers.table.GetItemText(0, 2) == caption
    assert frame.transfers.history.GetItemText(0, 1) == caption
    assert ui.view.status.text.startswith(caption)
    assert len(reviews) == (1 if change == "token" else 0)
    assert ui.preview_dialog is None and not errors
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
    assert "transfer_preview" not in frame.actions
    assert owner.remotes.ready and not state.errors
    refreshed = state.read_on_worker(state.config.repository.active)
    assert refreshed.config_id == original_binding.config_id
    assert refreshed.observation != original_binding.observation
    assert refreshed.observation.protection == original_binding.observation.protection

    def reject_old_review():
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(finished.run_id, confirmed=True)

    if change == "path":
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
    assert ui.current.run_id != finished.run_id and not ui.review_id
    assert len(reviews) == (2 if change == "token" else 1)
    assert frame.GetMenuBar().IsEnabled(frame.actions["transfer_start"])
    assert len(frame.transfers.runs) == 2 and not state.errors
    assert not state.read_on_worker(lambda: (state.root / "empty-destination").exists())
