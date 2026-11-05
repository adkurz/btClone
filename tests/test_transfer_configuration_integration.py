"""Real same-mode configuration updates between review and confirmed execution."""

import pytest
from test_crypt_remotes_integration import ready
from test_live_configuration import token
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.infrastructure.config_runtime import command


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("change", ["renewal", "unrelated", "grant"])
def test_real_config_updates_before_confirmed_start(
    configs, monkeypatch, source, mode, change
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    src, dst = root / "input", root / "output"
    src.mkdir()
    payload = b"only explicit confirmed execution writes this content\n"
    (src / "content.txt").write_bytes(payload)
    if not any(row.name == "unrelated" for row in remotes.list()):
        remotes.begin("unrelated", "local", {})
    remotes.begin("disk", "local", {})
    remotes.begin("input", "alias", {"remote": f"disk:{src}"})
    binding = config.verified_active()
    command(
        config.context(binding),
        ("config", "update", "disk", "token", token()),
        config.cancel,
    )
    config.reload()
    remote = next(row for row in remotes.list() if row.name == "input")
    service = TransferService(config)
    profile = TransferProfile.new(
        binding.config_id, "renewal", Endpoint("", remote.remote_id), Endpoint(str(dst))
    )
    service.save(profile)
    service.preview(profile.profile_id)
    reviewed = wait(service)
    assert reviewed.state == TransferState.REVIEW and reviewed.exit_code == 0
    assert not dst.exists()
    before = config.verified_active()
    if change == "unrelated":
        args = (
            "config",
            "update",
            "unrelated",
            "unknown_field",
            "updated-without-changing-the-transfer",
        )
    else:
        renewed = token(access_token="renewed-canary", expiry="2026-10-26T20:00:00Z")
        if change == "grant":
            renewed = token(refresh_token="different-grant-canary")
        args = ("config", "update", "disk", "token", renewed)
    command(config.context(before), args, config.cancel)
    if change == "grant":
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(reviewed.run_id, confirmed=True)
        assert service.review is None and not service.active() and not dst.exists()
        assert service.take_configuration_view().state == ConfigState.CHANGED
        assert len(service.history()) == 1
        result = service.poll()
        assert result.state == TransferState.INTERRUPTED
        assert (
            result.preview
            and result.exit_code == 0
            and result.issue == Issue.TRANSFER_REVIEW
        )
        assert not result.diagnostics
    else:
        service.execute(reviewed.run_id, confirmed=True)
        result = wait(service)
        assert result.state == TransferState.SUCCEEDED and result.exit_code == 0
        assert (dst / "content.txt").read_bytes() == payload
        assert (src / "content.txt").read_bytes() == payload
        assert config.repository.active().config_id == binding.config_id
        assert config.repository.active().observation.protection == mode
        assert config.repository.active().observation != before.observation
