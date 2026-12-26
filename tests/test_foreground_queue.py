"""Accepted user actions survive slow polls, follow-ups and nested UI delivery."""

from unittest.mock import MagicMock

import pytest
from test_background_polling import polling as polling

from btclone.domain.models import Issue, OperationError
from btclone.ui.controller import MAX_PENDING_ACTIONS, Controller


def enqueue(polling, name, complete=None, failed=None):
    def work():
        polling.calls.append(name)
        return name

    polling.owner.submit(
        work, complete or polling.delivered.append, "selection", failed=failed
    )


def test_multiple_actions_survive_in_fifo_order_before_more_polling(polling):
    owner = polling.owner
    owner._drain(None)
    for name in ("first", "second", "third"):
        enqueue(polling, name)
    assert len(owner.after_background) == 3
    for _ in range(4):
        polling.finish()
    assert polling.calls == ["mount", "first", "second", "third"]
    assert polling.delivered == polling.calls
    assert not owner.after_background and not owner.busy
    owner._drain(None)
    polling.finish()
    assert polling.calls[-1] == "transfer"


def test_completion_follow_up_cannot_discard_the_next_action(polling):
    owner = polling.owner
    owner._drain(None)
    enqueue(polling, "first", lambda _: enqueue(polling, "follow-up"))
    enqueue(polling, "second")
    for _ in range(4):
        polling.finish()
    assert polling.calls == ["mount", "first", "follow-up", "second"]
    assert not owner.after_background


@pytest.mark.parametrize("issue", [Issue.CONFIG_CONFLICT, Issue.UNEXPECTED])
def test_failed_action_keeps_its_cleanup_and_later_actions(polling, issue):
    owner = polling.owner
    owner.error = MagicMock()
    owner._drain(None)
    failed = MagicMock()

    def fail():
        polling.calls.append("failed")
        raise (
            OperationError(issue)
            if issue != Issue.UNEXPECTED
            else RuntimeError("private-canary")
        )

    complete = MagicMock()
    owner.submit(fail, complete, "configuration", failed=failed)
    enqueue(polling, "second")
    for _ in range(3):
        polling.finish()
    assert polling.calls == ["mount", "failed", "second"]
    failed.assert_called_once_with(issue)
    owner.error.assert_called_once_with(issue)
    complete.assert_not_called()
    assert "private-canary" not in repr(owner.events)


def test_nested_completion_loop_does_not_preempt_its_modal_owner(polling):
    owner = polling.owner

    def modal_completion(_):
        # Like ShowModal: another timer fires before this completion returns.
        owner._drain(None)
        assert len(owner.after_background) == 2 and not polling.pending

    polling.mount.observed = modal_completion
    owner._drain(None)
    enqueue(polling, "first")
    enqueue(polling, "second")
    owner.mounts = owner.transfers = None
    for _ in range(3):
        polling.finish()
    assert polling.calls == ["mount", "first", "second"]
    assert owner._delivering == 0


def test_modal_save_queued_behind_poll_can_finish_before_outer_actions(polling):
    owner = polling.owner
    owner._drain(None)

    def modal_completion(_):
        owner._drain(None)  # Status work begins inside the dialog's modal loop.
        assert owner.busy and owner.background
        enqueue(polling, "modal-save")
        polling.finish()  # Background result must admit the modal's own Save.
        assert owner.busy and len(polling.pending) == 1
        polling.finish()
        assert polling.delivered[-1] == "modal-save"
        assert len(owner.after_background) == 1  # Outer request still waits.

    enqueue(polling, "first", modal_completion)
    enqueue(polling, "second")
    for _ in range(3):
        polling.finish()
    assert polling.calls == ["mount", "first", "transfer", "modal-save", "second"]
    assert not owner.after_background and owner._delivering == 0


def test_full_queue_rejects_only_new_action_with_failure_cleanup(polling):
    owner = polling.owner
    owner._drain(None)
    for number in range(MAX_PENDING_ACTIONS):
        enqueue(polling, str(number))
    rejected, complete, failed = MagicMock(), MagicMock(), MagicMock()
    owner.error = MagicMock()
    owner.submit(rejected, complete, "selection", failed=failed)
    assert len(owner.after_background) == MAX_PENDING_ACTIONS
    failed.assert_called_once_with(Issue.WORK_QUEUE_FULL)
    owner.error.assert_called_once_with(Issue.WORK_QUEUE_FULL)
    for _ in range(MAX_PENDING_ACTIONS + 1):
        polling.finish()
    assert polling.calls == ["mount", *map(str, range(MAX_PENDING_ACTIONS))]
    rejected.assert_not_called()
    complete.assert_not_called()


def test_full_queue_error_modal_does_not_start_accepted_actions(polling):
    owner = polling.owner
    owner._drain(None)
    for number in range(MAX_PENDING_ACTIONS):
        enqueue(polling, str(number))
    owner.mounts = owner.transfers = None

    def modal_error(issue):
        assert issue == Issue.WORK_QUEUE_FULL
        polling.finish()
        owner._drain(None)
        assert (
            not polling.pending and len(owner.after_background) == MAX_PENDING_ACTIONS
        )

    owner.error = modal_error
    enqueue(polling, "rejected")
    assert owner._delivering == 0
    owner._drain(None)
    assert owner.busy and len(polling.pending) == 1


def test_shutdown_never_runs_waiting_actions_and_releases_their_references(polling):
    owner = polling.owner
    owner._drain(None)
    enqueue(polling, "must not run")
    owner.closing = True
    polling.finish()
    assert polling.calls == ["mount"] and not polling.pending
    owner.timer = MagicMock()
    owner.desktop.tray = MagicMock()
    owner.desktop.shutdown = MagicMock()
    owner.directory_picker = None
    owner.executor = MagicMock()
    Controller._dispose(owner)
    assert not owner.after_background
    owner.desktop.shutdown.close.assert_called_once_with()
    owner.executor.shutdown.assert_called_once_with(wait=False, cancel_futures=True)


def test_shutdown_keeps_only_picker_cleanup_behind_a_listing(polling):
    owner = polling.owner
    owner.timer = MagicMock()
    owner.desktop.tray = MagicMock()
    owner.desktop.shutdown = MagicMock()
    owner.directory_picker = MagicMock()
    owner.executor = MagicMock()
    owner._operation = MagicMock()
    Controller._dispose(owner)
    owner._operation.cancel.assert_called_once_with()
    owner.directory_picker.shutdown.assert_called_once_with()
    owner.executor.shutdown.assert_called_once_with(wait=False, cancel_futures=False)
