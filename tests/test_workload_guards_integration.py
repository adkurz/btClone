"""Real preview ownership and remote CRUD across both construction orders."""

from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import wait
from test_workload_guards import services

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("transfer_first", [False, True])
def test_source_changes_and_referenced_remote_deletion_are_guarded(
    configs, monkeypatch, mode, source, transfer_first
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    src, dst = root / "source", root / "destination"
    src.mkdir()
    (src / "content.txt").write_text("disposable preview input", encoding="utf-8")
    remotes.begin("guarded", "alias", {"remote": str(src)})
    remote = next(row for row in remotes.list() if row.name == "guarded")
    binding = config.verified_active()
    before = Path(binding.path).read_bytes()
    mounts, transfers = services(config, transfer_first)
    profile = TransferProfile.new(
        binding.config_id,
        "Guarded preview",
        Endpoint("", remote.remote_id),
        Endpoint(str(dst)),
    )
    transfers.save(profile)
    transfers.preview(profile.profile_id)
    try:
        with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
            config.accept(binding)
        with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
            ConfigTransactions(config).change_protection(binding.observation.protection)
        with pytest.raises(OperationError, match=Issue.REMOTE_CREATE_TRANSFER):
            remotes.begin("new-remote", "local", {}, defer_save=True)
        with pytest.raises(OperationError, match=Issue.REMOTE_CHANGE_TRANSFER):
            remotes.begin("guarded", "alias", {"remote": str(src)}, remote)
        with pytest.raises(OperationError, match=Issue.REMOTE_DELETE_TRANSFER):
            remotes.basic("delete", remote)
        assert remotes.setup is None
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            mounts.start(str(uuid4()))
        assert Path(binding.path).read_bytes() == before
        assert not dst.exists()
        result = wait(transfers)
        assert result.state == TransferState.REVIEW
        assert not config.workloads()
        # Saved references outlive the process and still block remote deletion.
        with pytest.raises(OperationError, match=Issue.REMOTE_DELETE_PROFILE):
            remotes.basic("delete", remote)
        assert Path(binding.path).read_bytes() == before
        transfers.delete(profile.profile_id)
        remotes.basic("delete", remote)
        assert all(row.remote_id != remote.remote_id for row in remotes.list())
    finally:
        if transfers.active():
            transfers.cancel.set()
            wait(transfers)
        transfers.discard_preview()
