"""Cancellation boundaries for real non-OAuth writes to the selected file."""

from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.remote_oauth import request_cancel
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_cancel_after_completed_rclone_step_reports_written_remote(
    configs, monkeypatch, mode
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    finish = remotes.finish

    def cancel_before_finish(setup):
        request_cancel(remotes)
        return finish(setup)

    monkeypatch.setattr(remotes, "finish", cancel_before_finish)
    result = remotes.begin("cancel-local", "local", {})
    assert result.question is None and remotes.setup is None
    assert {row.name for row in result.remotes} == {"unrelated", "cancel-local"}
    assert original.read_bytes() != before


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_cancel_before_next_non_oauth_provider_question(configs, monkeypatch, mode):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    result = remotes.begin("cancel-local", "local", {}, ask_all=True)
    assert result.question is not None
    written = original.read_bytes()
    assert written != before
    request_cancel(remotes)
    with pytest.raises(OperationError) as error:
        remotes.answer(result.question, result.question.option.default)
    assert error.value.issue == Issue.CANCELLED
    assert original.read_bytes() == written and remotes.setup is None
    assert {row.name for row in remotes.readback().remotes} == {
        "unrelated",
        "cancel-local",
    }
