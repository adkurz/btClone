"""Real source reuse retains copy, candidate and explicit-save boundaries."""

from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.application import config_commit
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_one_source_read_per_create_and_edit_with_fresh_save(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    binding = service.repository.active()
    path = Path(binding.path)
    original = path.read_bytes()
    before = service.definitions(binding)
    # Warm only public provider metadata, never definitions or credentials.
    remotes.registry(binding)
    reads, retained = [], []
    definitions = service.definitions
    prepare = remotes.transactions.commit.prepare

    def read(item):
        reads.append(item.path)
        return definitions(item)

    def preparing(*args, **kwargs):
        retained.append(kwargs["source_snapshot"])
        return prepare(*args, **kwargs)

    monkeypatch.setattr(service, "definitions", read)
    monkeypatch.setattr(remotes.transactions.commit, "prepare", preparing)
    remote = None
    for action in ("create", "edit"):
        reads.clear()
        if action == "create":
            result = remotes.begin("draft", "local", {"nounc": "true"}, defer_save=True)
        else:
            assert remote is not None
            result = remotes.begin(
                remote.name, remote.backend, {"nounc": "false"}, remote, defer_save=True
            )
        assert result.ready_to_save
        assert reads.count(str(path)) == 1
        # Candidate-copy and post-mutation readback must both remain real.
        assert len(reads) == 3 and all(item != str(path) for item in reads[1:])
        assert path.read_bytes() == original
        assert not retained[-1]._definitions
        with pytest.raises(OperationError) as expired:
            retained[-1].reuse(service, retained[-1].context.binding)
        assert expired.value.issue == Issue.CONFIG_CONFLICT
        reads.clear()
        saved = remotes.save_setup()
        assert any(item != str(path) for item in reads)
        assert str(path) in reads  # Publication still re-reads the real target.
        remote = next(r for r in saved.remotes if r.name == "draft")
        original = path.read_bytes()
        fields = definitions(service.repository.active())
        assert fields["draft"]["nounc"] == ("true" if action == "create" else "false")
        assert {key: value for key, value in fields.items() if key != "draft"} == before
        assert service.repository.active().observation.protection == mode
        assert remotes.setup is None and service.repository.pending() is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "fault",
    ["external", "identity", "copy_bytes", "during_copy", "candidate", "cancel"],
)
def test_source_reuse_faults_preserve_live_data_and_candidate_validation(
    configs, monkeypatch, mode, fault
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    binding = service.repository.active()
    path = Path(binding.path)
    original = expected = path.read_bytes()
    read = config_commit.read
    backup = remotes.transactions.backup
    definitions = service.definitions

    def changed_backup(item):
        nonlocal expected
        result = backup(item)
        if fault == "external":
            # Appending outside the encrypted payload still changes the exact
            # file revision. No later rclone call may reinterpret/overwrite it.
            expected = original + b"\n# external edit retained\n"
            path.write_bytes(expected)
        elif fault == "identity":
            replacement = root / "replacement.conf"
            replacement.write_bytes(original)
            replacement.replace(path)
        elif fault == "cancel":
            service.cancel.set()
        return result

    def copying(item):
        nonlocal expected
        data = read(item)
        if item == path:
            if fault == "copy_bytes":
                return data + b"\n# corrupt copy\n"
            if fault == "during_copy":
                expected = original + b"\n# edit during copy retained\n"
                path.write_bytes(expected)
        return data

    def candidate(item):
        value = definitions(item)
        if Path(item.path).name == "candidate.conf" and fault == "candidate":
            value["unrelated"]["unexpected"] = "readback mismatch"
        return value

    monkeypatch.setattr(remotes.transactions, "backup", changed_backup)
    monkeypatch.setattr(config_commit, "read", copying)
    monkeypatch.setattr(service, "definitions", candidate)
    expected_issue = (
        Issue.CANCELLED
        if fault == "cancel"
        else Issue.CONFIG_INVALID
        if fault == "candidate"
        else Issue.CONFIG_CONFLICT
    )
    try:
        with pytest.raises(OperationError) as error:
            remotes.begin("must-not-publish", "local", {}, defer_save=True)
        assert error.value.issue == expected_issue
    finally:
        service.cancel.clear()
    assert path.read_bytes() == expected
    assert remotes.setup is None
    pending = service.repository.pending()
    assert bool(pending) == (fault == "candidate")
    if pending:
        assert pending.phase == "prepared" and Path(pending.candidate).is_file()
    assert service.repository.active() == binding


@pytest.mark.integration
def test_lost_unlock_credential_after_snapshot_blocks_preparation(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.ENCRYPTED,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    binding = service.repository.active()
    path = Path(binding.path)
    before = path.read_bytes()
    backup = remotes.transactions.backup

    def removed(item):
        result = backup(item)
        service.secrets.delete(binding.credential)
        return result

    monkeypatch.setattr(remotes.transactions, "backup", removed)
    with pytest.raises(OperationError) as error:
        remotes.begin("must-not-publish", "local", {}, defer_save=True)
    assert error.value.issue == Issue.CONFIG_LOCKED
    assert path.read_bytes() == before
    assert remotes.setup is None and service.repository.pending() is None
