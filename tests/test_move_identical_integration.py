"""Real Move previews retain identical-file source removals and explicit consent."""

import os
from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewEntry,
    PreviewQuery,
    PreviewSide,
    PreviewType,
)
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)


def _owned_service(config, request):
    service = TransferService(config)

    def cleanup():
        try:
            if service.process is not None:
                service.cancel.set()
                wait(service, timeout=5)
        finally:
            service.discard_preview()

    request.addfinalizer(cleanup)
    return service


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mixed", [False, True], ids=["identical", "mixed"])
def test_real_move_identical_files_review_then_remove_sources(
    configs, monkeypatch, request, source, mode, mixed
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    src, dst = root / "move-source", root / "move-destination"
    src.mkdir()
    dst.mkdir()
    name = "nested/identisch ü.txt"
    payload = b"identical source and destination"
    for directory in (src, dst):
        (directory / "nested").mkdir()
        (directory / name).write_bytes(payload)
        os.utime(directory / name, ns=(1700000000000000000,) * 2)
    expected = {name: payload}
    if mixed:
        (src / "new.txt").write_bytes(b"new content")
        (src / "changed.txt").write_bytes(b"replacement content")
        (dst / "changed.txt").write_bytes(b"old")
        expected.update(
            {"new.txt": b"new content", "changed.txt": b"replacement content"}
        )
    (src / "excluded.tmp").write_bytes(b"excluded source")
    (dst / "destination-only.txt").write_bytes(b"preserve destination")
    binding = config.verified_active()
    original_config = Path(binding.path).read_bytes()
    service = _owned_service(config, request)
    profile = replace(
        TransferProfile.new(
            binding.config_id, "identical Move", Endpoint(str(src)), Endpoint(str(dst))
        ),
        kind=TransferKind.MOVE,
        checksum=True,
        excludes=("*.tmp",),
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW, (
        review.state,
        review.issue,
        review.added,
        review.changed,
        review.matched,
        review.report_errors,
        review.metrics,
        review.diagnostics,
        service.preview_page(review.run_id, PreviewQuery()).entries,
    )
    assert review.exit_code == 0 and review.metrics.errors == 0
    assert review.report_errors == 0 and review.matched == 1
    assert review.source_removals == len(expected)
    page = service.preview_page(review.run_id, PreviewQuery(kind=PreviewType.FILE))
    assert page.complete
    assert (
        PreviewEntry(
            name, PreviewSide.SOURCE, PreviewAction.REMOVE_SOURCE, size=len(payload)
        )
        in page.entries
    )
    removals = {
        row.path for row in page.entries if row.action == PreviewAction.REMOVE_SOURCE
    }
    assert removals == set(expected)
    assert not any(
        row.path in {"excluded.tmp", "destination-only.txt"} for row in page.entries
    )
    assert all(
        (src / path).read_bytes() == content for path, content in expected.items()
    )
    assert (dst / name).read_bytes() == payload
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, confirmed=False)
    assert all((src / path).exists() for path in expected)
    service.preview(profile.profile_id)
    fresh = wait(service)
    assert fresh.state == TransferState.REVIEW
    service.execute(fresh.run_id, confirmed=True)
    result = wait(service)
    assert result.state == TransferState.SUCCEEDED, result
    assert result.report_errors == 0 and result.metrics.errors == 0
    assert all(not (src / path).exists() for path in expected)
    assert all(
        (dst / path).read_bytes() == content for path, content in expected.items()
    )
    assert (src / "excluded.tmp").read_bytes() == b"excluded source"
    assert (dst / "destination-only.txt").read_bytes() == b"preserve destination"
    assert Path(binding.path).read_bytes() == original_config


@pytest.mark.integration
def test_real_move_failed_source_deletion_is_not_normalized(
    configs, monkeypatch, request
):
    import win32con
    import win32file

    config, _, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    src, dst = root / "locked-source", root / "locked-destination"
    src.mkdir()
    dst.mkdir()
    for directory in (src, dst):
        (directory / "locked.txt").write_bytes(b"preserve identical content")
        os.utime(directory / "locked.txt", ns=(1700000000000000000,) * 2)
    service = _owned_service(config, request)
    profile = replace(
        TransferProfile.new(
            config.verified_active().config_id,
            "locked Move",
            Endpoint(str(src)),
            Endpoint(str(dst)),
        ),
        kind=TransferKind.MOVE,
        checksum=True,
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW
    handle = win32file.CreateFile(
        str(src / "locked.txt"),
        win32con.GENERIC_READ,
        win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
        None,
        win32con.OPEN_EXISTING,
        0,
        None,
    )
    try:
        service.execute(review.run_id, confirmed=True)
        result = wait(service)
    finally:
        handle.Close()
    assert result.state == TransferState.FAILED and result.exit_code != 0
    assert result.report_errors == 1 and result.metrics.errors > 0
    assert result.diagnostics and service.review is None
    assert (src / "locked.txt").read_bytes() == b"preserve identical content"
    assert (dst / "locked.txt").read_bytes() == b"preserve identical content"
    assert service.history()[0] == result
    assert not list(
        (config.repository.directory / "transfer-previews").glob("*.sqlite3")
    )
