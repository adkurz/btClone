"""Real cancellation, stale selections and file/UUID crash reconciliation."""

from dataclasses import replace
from pathlib import Path

import pytest

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.remotes import RemoteService
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import Option, Question


def ready(service, mode=ConfigProtectionMode.PLAINTEXT):
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Phase4-setup-unlock-test-ä!"
        if mode == ConfigProtectionMode.ENCRYPTED
        else None,
    )
    return RemoteService(service)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_continuation_cancel_and_timeout(configs, mode):
    service, _ = configs
    remotes = ready(service, mode)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    result = remotes.begin("questions", "local", {}, ask_all=True)
    assert result.question and remotes.setup and service.repository.pending()
    assert original.read_bytes() == before
    result = remotes.answer(result.question, result.question.option.default)
    assert result.question
    candidate = Path(remotes.setup.pending.candidate)
    remotes.abort()
    assert not candidate.exists() and not service.repository.pending()
    assert original.read_bytes() == before
    result = remotes.begin("expired", "local", {}, ask_all=True)
    remotes.setup.started = 0
    with pytest.raises(OperationError) as error:
        remotes.answer(result.question, result.question.option.default)
    assert error.value.issue == Issue.TIMEOUT
    assert original.read_bytes() == before and not service.repository.pending()
    remotes.abort()
    assert not service.repository.pending()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_continuation_reaches_validated_commit(configs, mode):
    service, _ = configs
    remotes = ready(service, mode)
    result = remotes.begin("continued", "local", {}, ask_all=True)
    steps = 0
    while result.question:
        steps += 1
        assert steps < 100
        result = remotes.answer(result.question, result.question.option.default)
    assert steps > 1 and not service.repository.pending()
    assert result.remotes[0].name == "continued"
    assert service.repository.active().observation.protection == mode


@pytest.mark.integration
def test_stale_inputs_wrappers_and_recovery_ids(configs, monkeypatch):
    service, root = configs
    remotes = ready(service)
    created = remotes.begin("created", "local", {}).remotes[0]
    for bad in [
        replace(created, config_id=str(__import__("uuid").uuid4())),
        replace(created, revision="0" * 64),
        replace(created, name="unknown"),
    ]:
        with pytest.raises(OperationError) as error:
            remotes.editor(bad)
        assert error.value.issue == Issue.REMOTE_STALE
    for parameters, removed, backend, name in [
        ({"unknown": "value"}, (), "local", created.name),
        ({"nounc": "true"}, ("nounc",), "local", created.name),
        ({}, (), "ftp", created.name),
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
    assert not service.repository.pending()
    original = Path(service.repository.active().path)
    original_bytes = original.read_bytes()
    with monkeypatch.context() as change:
        old = service.repository.save

        def failed_save(binding, expected, *, clear_pending=False):
            if clear_pending:
                raise OperationError(Issue.STATE_STORAGE)
            return old(binding, expected, clear_pending=clear_pending)

        change.setattr(service.repository, "save", failed_save)
        with pytest.raises(OperationError):
            remotes.basic("rename", created, "recovered")
    assert original.read_bytes() != original_bytes
    assert service.repository.pending().phase == "written"
    ConfigTransactions(service).reconcile()
    recovered = remotes.list()[0]
    assert recovered.remote_id == created.remote_id and recovered.name == "recovered"
    assert not service.repository.pending()
    with original.open("ab") as stream:
        stream.write(b"\n# independent editor\n")
    with pytest.raises(OperationError) as error:
        remotes.basic("delete", recovered)
    assert error.value.issue == Issue.CONFIG_CONFLICT
    assert original.read_bytes().endswith(b"# independent editor\n")
