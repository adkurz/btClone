"""Real rclone preview evidence in all supported configuration/protection modes."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewAction as A
from btclone.domain.transfer_preview import PreviewEntry, PreviewQuery
from btclone.domain.transfer_preview import PreviewSide as S
from btclone.domain.transfer_preview import PreviewType as T
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_preview_catalog_copy_sync_move_expiry_and_no_config_changes(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    src, dst = root / "preview-source", root / "preview-destination"
    for path in (
        src,
        dst,
        src / "nested",
        src / "empty-source",
        dst / "old",
        dst / "empty-old",
    ):
        path.mkdir()
    (src / "nested" / "日本語.txt").write_bytes(b"new content")
    (src / "changed.txt").write_bytes(b"changed source content")
    (src / "filtered.tmp").write_bytes(b"excluded")
    (dst / "changed.txt").write_bytes(b"old")
    (dst / "old" / "obsolete.txt").write_bytes(b"delete this")
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            binding.config_id, "preview catalog", Endpoint(str(src)), Endpoint(str(dst))
        ),
        excludes=("*.tmp",),
    )
    service.save(profile)
    service.preview(profile.profile_id)
    copy = wait(service)
    assert copy.state == TransferState.REVIEW
    copy_rows = service.preview_page(copy.run_id, PreviewQuery()).entries
    assert (
        PreviewEntry("nested/日本語.txt", S.DESTINATION, A.CREATE, size=11) in copy_rows
    )
    assert PreviewEntry("changed.txt", S.DESTINATION, A.OVERWRITE, size=22) in copy_rows
    assert not any(r.action == A.DELETE for r in copy_rows)
    assert not any("filtered" in r.path or "empty-source" in r.path for r in copy_rows)
    assert (dst / "changed.txt").read_bytes() == b"old"
    old_catalog = service.preview_catalog.path
    profile = replace(profile, kind=TransferKind.SYNC)
    service.save(profile)
    service.preview(profile.profile_id)
    sync = wait(service)
    assert sync.state == TransferState.REVIEW
    assert not old_catalog.exists()
    page = service.preview_page(sync.run_id, PreviewQuery())
    assert page.complete
    assert (
        PreviewEntry("old/obsolete.txt", S.DESTINATION, A.DELETE, size=11)
        in page.entries
    )
    for path in ("old", "empty-old"):
        assert PreviewEntry(path, S.DESTINATION, A.DELETE, T.DIRECTORY) in page.entries
    assert (
        PreviewEntry("nested", S.DESTINATION, A.CONTAINS, T.DIRECTORY) in page.entries
    )
    assert (dst / "old" / "obsolete.txt").exists()
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.preview_page(copy.run_id, PreviewQuery())
    reviewed, prepared, timestamp = service.review
    service.review = reviewed, prepared, timestamp - 301
    assert service.preview_page(sync.run_id, PreviewQuery()).entries == page.entries
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(sync.run_id, confirmed=True)
    assert (dst / "old" / "obsolete.txt").exists()
    service.preview(profile.profile_id)
    refreshed = wait(service)
    service.execute(refreshed.run_id, confirmed=True)
    assert wait(service).state == TransferState.SUCCEEDED
    assert not (dst / "old").exists() and not (dst / "empty-old").exists()
    assert (dst / "nested" / "日本語.txt").read_bytes() == b"new content"
    assert service.preview_catalog is None
    move_source, move_destination = root / "move-source", root / "move-destination"
    move_source.mkdir()
    (move_source / "move.txt").write_bytes(b"move exact content")
    profile = replace(
        profile,
        kind=TransferKind.MOVE,
        source=Endpoint(str(move_source)),
        destination=Endpoint(str(move_destination)),
    )
    service.save(profile)
    service.preview(profile.profile_id)
    moved = wait(service)
    assert moved.state == TransferState.REVIEW
    rows = service.preview_page(moved.run_id, PreviewQuery()).entries
    assert PreviewEntry("move.txt", S.SOURCE, A.REMOVE_SOURCE, size=18) in rows
    assert PreviewEntry("move.txt", S.DESTINATION, A.CREATE, size=18) in rows
    assert (move_source / "move.txt").exists() and not move_destination.exists()
    service.execute(moved.run_id, confirmed=True)
    assert wait(service).state == TransferState.SUCCEEDED
    assert not (move_source / "move.txt").exists()
    assert (move_destination / "move.txt").read_bytes() == b"move exact content"
    assert Path(binding.path).read_bytes() == original
    assert config.repository.active() == binding
    assert not any(
        "obsolete.txt" in repr(r) or "日本語.txt" in repr(r) for r in service.history()
    )
