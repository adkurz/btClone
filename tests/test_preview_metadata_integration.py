"""Real timestamp-only previews preserve data and require explicit execution."""

import os
from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.transfer_preview import PreviewAction as A
from btclone.domain.transfer_preview import PreviewQuery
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
def test_real_timestamp_only_copy_and_sync_previews(configs, monkeypatch, source, mode):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    src, dst = root / "source", root / "destination"
    for directory in (src, dst):
        (directory / "nested").mkdir(parents=True)
    source_file, destination_file = (p / "nested" / "same ü.txt" for p in (src, dst))
    payload = b"identical content; only properties differ"
    for file in (source_file, destination_file):
        file.write_bytes(payload)
    os.utime(source_file, (1700000000, 1700000000))
    service = TransferService(config)
    profile = TransferProfile.new(
        binding.config_id, "file properties", Endpoint(str(src)), Endpoint(str(dst))
    )
    try:
        for kind in (TransferKind.COPY, TransferKind.SYNC):
            os.utime(destination_file, (1600000000, 1600000000))
            before = destination_file.stat().st_mtime_ns
            profile = replace(profile, kind=kind)
            service.save(profile)
            service.preview(profile.profile_id)
            review = wait(service)
            assert review.state == TransferState.REVIEW and review.matched == 1
            assert review.added == review.changed == review.removed == 0
            page = service.preview_page(
                review.run_id, PreviewQuery(action=A.METADATA, kind=T.FILE)
            )
            assert page.complete and page.filtered == 1
            entry = page.entries[0]
            assert (entry.path, entry.side, entry.action, entry.kind) == (
                "nested/same ü.txt",
                S.DESTINATION,
                A.METADATA,
                T.FILE,
            )
            assert destination_file.stat().st_mtime_ns == before
            assert destination_file.read_bytes() == source_file.read_bytes() == payload
            assert service.review is not None and not service.active()
            service.execute(review.run_id, confirmed=True)
            assert wait(service).state == TransferState.SUCCEEDED
            assert destination_file.stat().st_mtime_ns == source_file.stat().st_mtime_ns
            assert destination_file.read_bytes() == source_file.read_bytes() == payload
        assert Path(binding.path).read_bytes() == original
        assert config.repository.active() == binding
        assert "same ü.txt" not in repr(service.history())
    finally:
        service.discard_preview()
