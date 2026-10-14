"""Real non-OAuth continuations share the setup publication cancellation gate."""

from pathlib import Path

import pytest
from test_phase5_remotes import ready

from rclone_manager.application.remote_oauth import request_cancel
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_cancel_non_oauth_after_validation_before_publication(
    configs, monkeypatch, mode
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    finish = remotes.finish

    def cancel_before_finish(setup):
        assert request_cancel(remotes)
        return finish(setup)

    monkeypatch.setattr(remotes, "finish", cancel_before_finish)
    with pytest.raises(OperationError) as error:
        remotes.begin("cancel-local", "local", {})
    assert error.value.issue == Issue.CANCELLED
    assert original.read_bytes() == before and remotes.setup is None
    assert service.repository.pending() is None
    assert not remotes.auth_committing.is_set()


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
    assert request_cancel(remotes)
    with pytest.raises(OperationError) as error:
        remotes.answer(result.question, result.question.option.default)
    assert error.value.issue == Issue.CANCELLED
    assert original.read_bytes() == before and remotes.setup is None
    assert service.repository.pending() is None
