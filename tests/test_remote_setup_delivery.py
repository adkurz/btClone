"""Rejected setup steps release UI ownership without retrying draft operations."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import wx
from test_background_polling import polling as polling

from btclone.domain.models import Issue
from btclone.ui.controller import MAX_PENDING_ACTIONS
from btclone.ui.remote_setup import RemoteSetup


@pytest.fixture
def setup(polling):
    session = RemoteSetup.__new__(RemoteSetup)
    session.owner = polling.owner
    session.owner.error = MagicMock()
    session._ = lambda text: text
    session.form = MagicMock()
    session.service = SimpleNamespace(setup=None, abort=MagicMock())
    session.started = True
    session.busy = session.authorizing = session.cancelled = False
    session.returning = session.ready = False
    session.question = object()
    session.url = "private-url-canary"
    session.display = MagicMock()
    for name in ("cancel", "fields", "manual", "open", "status"):
        setattr(session, name, MagicMock())
    enabled = [True]
    session.cancel.Enable.side_effect = lambda value=True: enabled.__setitem__(0, value)
    session.cancel.IsEnabled.side_effect = lambda: enabled[0]
    return session


def reject(setup, polling, failure):
    owner = setup.owner
    if failure == "queue":
        owner.busy = owner.background = True
        owner.after_background.extend(
            (0, MagicMock()) for _ in range(MAX_PENDING_ACTIONS)
        )
        return Issue.WORK_QUEUE_FULL
    owner.executor.submit = MagicMock(
        side_effect=RuntimeError("private-admission-canary")
    )
    return Issue.UNEXPECTED


@pytest.mark.parametrize("failure", ["queue", "executor"])
@pytest.mark.parametrize("step", ["prepare", "answer", "save", "back", "cancel"])
def test_rejected_step_restores_cancel_without_replaying_work(
    setup, polling, failure, step
):
    setup.authorizing = step == "answer"
    setup.returning = step == "back"
    setup.cancelled = step == "cancel"
    draft = object() if step != "prepare" else None
    setup.service.setup = draft
    issue = reject(setup, polling, failure)
    work = MagicMock()
    setup.run(work, cancellable=step in {"answer", "save"})
    if failure == "executor":
        setup.owner._drain(None)
    assert not setup.busy and not setup.authorizing
    assert not setup.cancelled and not setup.returning and not setup.ready
    assert setup.question is None and not setup.url
    assert setup.cancel.IsEnabled()
    setup.status.SetFocus.assert_called()
    setup.form.next.Disable.assert_called()
    setup.open.Hide.assert_called_once()
    setup.manual.Hide.assert_called_once()
    setup.owner.error.assert_called_once_with(issue)
    setup.service.abort.assert_not_called()
    work.assert_not_called()
    setup.form.EndModal.assert_not_called()
    assert setup.service.setup is draft
    assert "canary" not in repr(setup.display.call_args)
    if failure == "queue":
        assert len(setup.owner.after_background) == MAX_PENDING_ACTIONS
    if draft is None:
        setup.close(wx.CommandEvent())
        setup.form.EndModal.assert_called_once_with(wx.ID_CANCEL)


@pytest.mark.parametrize("failure", ["queue", "executor"])
def test_rejected_cleanup_can_be_requested_again_without_recursive_submission(
    setup, polling, failure
):
    setup.service.setup = draft = object()
    issue = reject(setup, polling, failure)
    for attempt in range(2):
        setup.close(wx.CommandEvent())
        if failure == "executor":
            setup.owner._drain(None)
        assert not setup.busy and not setup.cancelled and setup.cancel.IsEnabled()
        assert setup.owner.error.call_count == attempt + 1
        assert setup.owner.error.call_args.args == (issue,)
        assert setup.service.setup is draft
        setup.service.abort.assert_not_called()
        setup.form.EndModal.assert_not_called()
