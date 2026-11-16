"""Real cancellation, stale selections and stable remote identities."""

from dataclasses import replace
from pathlib import Path

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Option, Question


def ready(service, mode=ConfigProtectionMode.PLAINTEXT):
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Remote-setup-unlock-test-ä!"
        if mode == ConfigProtectionMode.ENCRYPTED
        else None,
    )
    return RemoteService(service)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_continuation_cancel_and_timeout(configs, mode):
    service, _ = configs
    remotes = ready(service, mode)
    result = remotes.begin("questions", "local", {}, ask_all=True)
    assert result.question and remotes.setup
    result = remotes.answer(result.question, result.question.option.default)
    assert result.question
    remotes.abort()
    assert remotes.setup is None
    assert "questions" in service.definitions(service.verified_active())

    result = remotes.begin("expired", "local", {}, ask_all=True)
    remotes.setup.started = 0
    with pytest.raises(OperationError) as error:
        remotes.answer(result.question, result.question.option.default)
    assert error.value.issue == Issue.TIMEOUT
    assert remotes.setup is None
    remotes.abort()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_continuation_completes_live_setup(configs, mode):
    service, _ = configs
    remotes = ready(service, mode)
    result = remotes.begin("continued", "local", {}, ask_all=True)
    steps = 0
    while result.question:
        steps += 1
        assert steps < 100
        result = remotes.answer(result.question, result.question.option.default)
    assert steps > 1
    assert result.remotes[0].name == "continued"
    assert service.repository.active().observation.protection == mode


@pytest.mark.integration
def test_stale_remote_inputs_and_rename_after_failed_readback(configs, monkeypatch):
    service, root = configs
    remotes = ready(service)
    created = remotes.begin("created", "local", {}).remotes[0]
    for bad in [
        replace(created, config_id=str(__import__("uuid").uuid4())),
        replace(created, name="unknown"),
    ]:
        with pytest.raises(OperationError) as error:
            remotes.editor(bad)
        assert error.value.issue == Issue.REMOTE_STALE
    for parameters, removed, backend, name in [
        ({"unknown": "value"}, (), "local", created.name),
        ({"nounc": "true"}, ("nounc",), "local", created.name),
        ({}, (), "local", "newname"),
    ]:
        with pytest.raises(OperationError):
            remotes.begin(name, backend, parameters, created, removed)
    for action, name in [("invalid", "other"), ("duplicate", created.name)]:
        with pytest.raises(OperationError):
            remotes.basic(action, created, name)
    with pytest.raises(OperationError):
        remotes.begin(created.name, "local", {})
    with pytest.raises(OperationError):
        remotes.begin("missing", "unknown", {})
    with pytest.raises(OperationError):
        remotes.begin("missing", "ftp", {})
    with pytest.raises(OperationError):
        remotes.answer(Question(Option("port", "")), "22")
    remotes.begin("questions", "local", {}, ask_all=True)
    with pytest.raises(OperationError):
        remotes.answer(Question(Option("unasked", "")), "bad")
    original = Path(service.repository.active().path)
    original_bytes = original.read_bytes()
    with monkeypatch.context() as change:

        def failed_save(*args):
            raise OperationError(Issue.STATE_STORAGE)

        change.setattr(service.repository, "save", failed_save)
        with pytest.raises(OperationError):
            remotes.basic("rename", created, "recovered")
    assert original.read_bytes() != original_bytes
    recovered = next(remote for remote in remotes.list() if remote.name == "recovered")
    assert recovered.remote_id == created.remote_id
