"""Real transfers can include the configuration selected through a junction."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import run, wait
from transfer_link_helpers import junction, require_junction_traversal

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.transfers import (
    Endpoint,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure.config_environment import location_context
from btclone.infrastructure.config_files import observe, write_private


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_copy_includes_linked_configuration_and_follows_live_binding(
    configs, monkeypatch, source, mode
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    physical = root / "physical"
    physical.mkdir()
    actual = physical / "config-area"
    actual.mkdir()
    remotes.begin("physical-root", "alias", {"remote": str(physical)})
    remotes.begin("nested-alias", "alias", {"remote": "physical-root:"})
    row = next(row for row in remotes.list() if row.name == "nested-alias")
    before = config.verified_active()
    original = Path(before.path).read_bytes()
    target = actual / "active.conf"
    link = root / "config-junction"
    src, dst = root / "input", root / "output"
    src.mkdir()
    (src / "payload.txt").write_bytes(b"safe sibling exact bytes")
    service = TransferService(config)

    with junction(link, actual):
        require_junction_traversal(link)
        Path(before.path).rename(target)
        approved = link / target.name
        if source == ConfigSourceMode.RCLONE_DEFAULT:
            monkeypatch.setenv("RCLONE_CONFIG", str(approved))
        # Adopt through the real service, retaining the logical UUID, protection,
        # credential generation and working directory of the same file.
        view = config.accept(
            replace(
                before,
                path=str(approved),
                observation=observe(approved),
                location_context=location_context(source),
            )
        )
        binding = view.binding
        assert binding is not None and binding.config_id == before.config_id
        assert binding.path == str(approved)
        assert binding.observation.target == str(target)
        assert approved.read_bytes() == original
        profile = TransferProfile.new(
            binding.config_id,
            "Copy with linked configuration",
            Endpoint(str(src)),
            Endpoint(str(dst)),
        )
        copy_config = replace(
            profile,
            source=Endpoint("config-area", row.remote_id),
            destination=Endpoint(str(root / "copied-configuration")),
        )
        result = run(service, copy_config)
        assert result.config_path == str(approved)
        assert (root / "copied-configuration" / target.name).read_bytes() == original
        assert approved.read_bytes() == original
        service.save(profile)
        service.preview(profile.profile_id)
        review = wait(service)

    # The reviewed copy uses the current file at the approved junction path.
    changed = root / "changed-target"
    changed.mkdir()
    changed_config = changed / target.name
    write_private(changed_config, original)
    with junction(link, changed):
        service.execute(review.run_id, confirmed=True)
        result = wait(service)
        assert result.state == TransferState.SUCCEEDED and result.config_path == str(
            approved
        )
        assert (dst / "payload.txt").read_bytes() == b"safe sibling exact bytes"
        current = config.repository.active()
        assert current.config_id == binding.config_id and current.path == binding.path
        assert current.observation.target == str(changed_config)
        assert current.observation.protection == mode
    assert target.read_bytes() == changed_config.read_bytes() == original
