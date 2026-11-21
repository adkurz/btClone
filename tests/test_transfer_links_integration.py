"""Real transfer link handling is determined by the selected rclone backend."""

import pytest
from test_crypt_remotes_integration import ready, selected
from test_transfers_integration import run
from transfer_link_helpers import junction, require_junction_traversal

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.transfers import Endpoint, TransferProfile


@pytest.mark.integration
@pytest.mark.parametrize("follow", [False, True])
def test_copy_uses_rclone_junction_handling(configs, monkeypatch, follow):
    config, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    source, linked, destination = (
        root / name for name in ("source", "linked", "destination")
    )
    for folder in (source, linked, destination):
        folder.mkdir()
    (source / "ordinary.txt").write_bytes(b"ordinary data")
    (linked / "payload.txt").write_bytes(b"junction data")
    backups = config.repository.directory / "config-backups"
    backups.mkdir(exist_ok=True)
    original = backups / "fixture.conf"
    original.write_bytes(b"disposable hardlink data")
    (source / "hardlink.conf").hardlink_to(original)
    target = root / "destination-link"
    options = "copy_links=true" if follow else "copy_links=false"
    remotes.begin(
        "source-tree", "alias", {"remote": f":local,{options}:{source.as_posix()}"}
    )
    remote = selected(remotes, "source-tree")
    profile = TransferProfile.new(
        remote.config_id,
        "Copy junction tree",
        Endpoint("", remote.remote_id),
        Endpoint(str(target)),
    )
    with junction(source / "branch", linked), junction(target, destination):
        require_junction_traversal(target)
        require_junction_traversal(source / "branch")
        result = run(TransferService(config), profile)
        assert result.destination == str(target)
    assert (destination / "ordinary.txt").read_bytes() == b"ordinary data"
    assert (destination / "hardlink.conf").read_bytes() == original.read_bytes()
    copied = destination / "branch" / "payload.txt"
    if follow:
        assert copied.read_bytes() == b"junction data"
    else:
        assert not copied.exists()
