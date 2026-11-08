"""Failure cleanup keeps the original error and exact configuration delivery order."""

import queue
from collections import deque
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.controller import Controller


def test_invalid_activity_code_is_rejected_before_any_operation_runs():
    owner = Controller.__new__(Controller)
    work = MagicMock()
    with pytest.raises(ValueError, match="Unknown activity code"):
        owner.submit(work, MagicMock(), "private-invalid-code")
    work.assert_not_called()


def test_activity_warning_does_not_touch_a_frame_closed_by_completion():
    owner = Controller.__new__(Controller)
    owner.closing = True
    owner.activity_issue = Issue.NONE
    owner.frame = MagicMock()
    owner.frame.SetStatusText.side_effect = RuntimeError("Destroyed frame")
    owner.activity_status(Issue.ACTIVITY_STORAGE)
    assert owner.activity_issue == Issue.ACTIVITY_STORAGE
    owner.frame.SetStatusText.assert_not_called()


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("unexpected", [None, False, True])
def test_operation_callbacks_wait_for_configuration_and_preserve_errors(
    monkeypatch, deferred, unexpected
):
    delivered = []
    view = ConfigView(None, ConfigState.UNAVAILABLE)
    owner = Controller.__new__(Controller)
    owner.transfers = None
    owner.busy = owner.background = deferred
    owner.closing = False
    owner.after_background = deque()
    owner._delivering = 0
    owner._ = lambda text: text
    owner._enable = lambda enabled: None
    owner.frame = SimpleNamespace(SetStatusText=lambda text: None)
    owner.logger = MagicMock()
    owner.operation_activity = OperationActivity(owner.logger)
    owner.activity_status = MagicMock()
    owner.events = []
    owner.results = queue.Queue()
    owner.mounts = SimpleNamespace(
        service=SimpleNamespace(take_configuration_view=lambda: view)
    )
    owner.configuration = SimpleNamespace(
        render=lambda value: delivered.append(("configuration", value))
    )
    owner.error = lambda issue: delivered.append(("error", issue))
    owner.executor = SimpleNamespace(submit=lambda work: work())

    def work():
        if unexpected is None:
            return Issue.NONE
        raise (
            OSError("private-canary")
            if unexpected
            else OperationError(Issue.MOUNT_START)
        )

    success = MagicMock(side_effect=lambda value: delivered.append(("success", value)))
    owner.submit(
        work,
        success,
        "mount",
        failed=lambda issue: delivered.append(("failed", issue)),
    )
    if deferred:
        assert owner.results.empty() and owner.after_background
        owner.busy = owner.background = False
        owner.after_background.popleft()[1]()
    assert not delivered and not owner.events
    owner.operation_activity.close(timeout=3)
    owner.results.get_nowait()()
    if unexpected is None:
        assert delivered == [("configuration", view), ("success", Issue.NONE)]
        success.assert_called_once_with(Issue.NONE)
        owner.logger.info.assert_called_once()
        assert [(event.code, event.issue) for event in owner.events] == [
            ("mount", Issue.NONE)
        ]
        owner.activity_status.assert_called_once_with(Issue.NONE)
        return
    issue = Issue.UNEXPECTED if unexpected else Issue.MOUNT_START
    assert delivered == [
        ("configuration", view),
        ("failed", issue),
        ("error", issue),
    ]
    success.assert_not_called()
    owner.logger.info.assert_called_once()
    assert [(event.code, event.issue) for event in owner.events] == [("error", issue)]
    owner.activity_status.assert_called_once_with(Issue.NONE)


@pytest.mark.parametrize(
    "deferred,background", [(False, False), (False, True), (True, False)]
)
@pytest.mark.parametrize("outcome", ["saved", "typed", "unexpected"])
def test_logging_failure_keeps_actual_result_and_configuration_order(
    deferred, outcome, background
):
    delivered, calls = [], []
    view = ConfigView(None, ConfigState.CHANGED)
    owner = Controller.__new__(Controller)
    owner.busy = owner.background = deferred
    owner.closing = False
    owner.after_background = deque()
    owner._delivering = 0
    owner._ = lambda text: text
    owner._enable = lambda enabled: None
    owner.frame = SimpleNamespace(SetStatusText=lambda text: None)
    owner.logger = MagicMock()
    owner.logger.info.side_effect = OSError("private-logging-canary")
    owner.operation_activity = OperationActivity(owner.logger)
    owner.events = []
    owner.results = queue.Queue()
    owner.mounts = None
    owner.transfers = SimpleNamespace(
        service=SimpleNamespace(take_configuration_view=lambda: view)
    )
    owner.configuration = SimpleNamespace(
        render=lambda value: delivered.append(("configuration", value))
    )
    owner.error = lambda issue: delivered.append(("error", issue))
    owner.activity_status = lambda issue: delivered.append(("logging", issue))
    owner.executor = SimpleNamespace(submit=lambda work: work())

    def work():
        calls.append(True)
        if outcome != "saved":
            raise (
                OperationError(Issue.CONFIG_CONFLICT)
                if outcome == "typed"
                else RuntimeError("private-operation-canary")
            )
        return "durably saved"

    # Queueing foreground work behind a background operation must preserve the
    # same failed callback. Background polling itself is not a deferred action.
    owner.submit(
        work,
        lambda value: delivered.append(("success", value)),
        "transfer",
        background=background and not deferred,
        failed=lambda issue: delivered.append(("failed", issue)),
    )
    if deferred:
        assert owner.after_background and not calls
        owner.busy = owner.background = False
        owner.after_background.popleft()[1]()
    assert calls == [True] and not delivered
    owner.operation_activity.close(timeout=3)
    owner.results.get_nowait()()
    assert delivered[0] == ("configuration", view)
    if outcome == "saved":
        assert delivered[1] == ("success", "durably saved")
        assert not any(key in {"failed", "error"} for key, _ in delivered)
    else:
        issue = Issue.CONFIG_CONFLICT if outcome == "typed" else Issue.UNEXPECTED
        assert delivered[1] == ("failed", issue)
        if not (background and not deferred):
            assert delivered[2] == ("error", issue)
    if outcome != "saved" or not (background and not deferred):
        assert delivered[-1] == ("logging", Issue.ACTIVITY_STORAGE)
    assert "canary" not in repr(owner.events)
    assert calls == [True]


@pytest.fixture
def delivery_owner():
    owner = Controller.__new__(Controller)
    owner.busy = owner.background = owner.closing = False
    owner.after_background = deque()
    owner._delivering = 0
    owner._ = lambda value: value
    owner._enable = MagicMock()
    owner.frame = MagicMock()
    owner.logger = MagicMock()
    owner.operation_activity = OperationActivity(owner.logger)
    owner.activity_status = MagicMock()
    owner.events = []
    owner.results = queue.Queue()
    owner.mounts = owner.transfers = owner.remotes = None
    owner.configuration = SimpleNamespace(render=MagicMock())
    owner.error = MagicMock()
    owner.executor = SimpleNamespace(submit=lambda work: work())
    yield owner
    owner.operation_activity.close(timeout=3)


@pytest.mark.parametrize("fault", ["readback", "render", "activity", "classification"])
@pytest.mark.parametrize("work_fails", [False, True])
def test_post_operation_faults_do_not_drop_or_replay_terminal_callbacks(
    delivery_owner, monkeypatch, fault, work_fails
):
    owner = delivery_owner
    view = ConfigView(None, ConfigState.READY)
    owner._take_configuration_view = MagicMock(return_value=view)
    owner.remotes = SimpleNamespace(ready=True, writable=True)
    if fault == "readback":
        owner._take_configuration_view.side_effect = OSError("private-readback-canary")
    elif fault == "render":
        owner.configuration.render.side_effect = RuntimeError("private-render-canary")
    elif fault == "activity":
        monkeypatch.setattr(
            owner.operation_activity,
            "append",
            MagicMock(side_effect=OSError("private-event-canary")),
        )
    else:
        monkeypatch.setattr(
            "btclone.ui.controller.result_issue",
            MagicMock(side_effect=ValueError("private-classification-canary")),
        )
    work = MagicMock(return_value="durably saved")
    if work_fails:
        work.side_effect = OperationError(Issue.TRANSFER_INPUT)
    success, failed = MagicMock(), MagicMock()
    owner.submit(work, success, "transfer", failed=failed)
    owner.results.get_nowait()()
    work.assert_called_once()
    if work_fails:
        success.assert_not_called()
        failed.assert_called_once_with(Issue.TRANSFER_INPUT)
    else:
        success.assert_called_once_with("durably saved")
        failed.assert_not_called()
    if fault in {"readback", "render"}:
        owner.error.assert_any_call(Issue.UNEXPECTED)
    if fault == "readback":
        owner.configuration.render.assert_called_once_with(
            ConfigView(None, ConfigState.UNAVAILABLE)
        )
    if fault == "render":
        assert owner.configuration.current.state == ConfigState.UNAVAILABLE
        assert not owner.remotes.ready and not owner.remotes.writable
    assert owner.results.empty() and "canary" not in repr(owner.events)


def test_executor_rejection_releases_pending_modal_without_running_work(delivery_owner):
    owner = delivery_owner
    owner.executor = SimpleNamespace(
        submit=MagicMock(side_effect=RuntimeError("private-executor-canary"))
    )
    work, success, failed = MagicMock(), MagicMock(), MagicMock()
    owner.submit(work, success, "transfer", failed=failed)
    owner.results.get_nowait()()
    work.assert_not_called()
    success.assert_not_called()
    failed.assert_called_once_with(Issue.UNEXPECTED)
    owner.error.assert_called_once_with(Issue.UNEXPECTED)


def test_failed_success_presentation_calls_modal_cleanup_once(delivery_owner):
    owner = delivery_owner
    failed = MagicMock()
    owner.submit(
        lambda: "saved",
        MagicMock(side_effect=RuntimeError("private-ui-canary")),
        "transfer",
        failed=failed,
    )
    owner.results.get_nowait()()
    failed.assert_called_once_with(Issue.UNEXPECTED)
    owner.error.assert_called_once_with(Issue.UNEXPECTED)


def test_prework_enable_failure_runs_modal_cleanup_without_starting_save(
    delivery_owner,
):
    owner = delivery_owner
    owner._enable.side_effect = RuntimeError("private-enable-canary")
    work, success, failed = MagicMock(), MagicMock(), MagicMock()
    owner.submit(work, success, "transfer", failed=failed)
    owner.results.get_nowait()()
    work.assert_not_called()
    success.assert_not_called()
    failed.assert_called_once_with(Issue.UNEXPECTED)
    owner.error.assert_called_once_with(Issue.UNEXPECTED)


def test_cleanup_exception_is_reported_without_replaying_callback(delivery_owner):
    owner = delivery_owner
    success = MagicMock(side_effect=RuntimeError("private-result-canary"))
    failed = MagicMock(side_effect=RuntimeError("private-cleanup-canary"))
    owner.submit(lambda: "saved", success, "transfer", failed=failed)
    owner.results.get_nowait()()
    success.assert_called_once_with("saved")
    failed.assert_called_once_with(Issue.UNEXPECTED)
    owner.error.assert_called_once_with(Issue.UNEXPECTED)
