"""Disposable real CLI transfers; no production configurations or cloud content."""

import time
from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewQuery, PreviewType
from btclone.domain.transfers import (
    Endpoint,
    TransferDiagnostic,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.domain.transfers import (
    TransferDiagnosticKind as DiagnosticKind,
)
from btclone.infrastructure.transfer_store import TransferStore


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_selected_rclone_defaults_match_public_metadata(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    service = TransferService(config)
    defaults = service.defaults(binding.config_id)
    with service.remotes.controller(binding).running() as rc:
        raw = rc.call("options/info", {"blocks": "main"})
    oracle = {row["Name"]: row["Default"] for row in raw["main"]}
    assert defaults.transfers == oracle["transfers"]
    assert defaults.checkers == oracle["checkers"]
    assert defaults.max_delete == oracle["max_delete"]
    assert defaults.checksum == oracle["checksum"]
    assert oracle["bwlimit"] == "" and defaults.bandwidth == 0
    assert defaults.bisync.conflict_resolve == "none"
    assert defaults.bisync.conflict_loser == "num"
    assert defaults.bisync.check_sync == "true"
    src, dst = root / "defaults-source", root / "defaults-destination"
    src.mkdir()
    (src / "content.txt").write_bytes(b"real upstream defaults")
    profile = replace(
        TransferProfile.new(
            binding.config_id,
            "upstream defaults",
            Endpoint(str(src)),
            Endpoint(str(dst)),
        ),
        bandwidth=defaults.bandwidth,
        transfers=defaults.transfers,
        checkers=defaults.checkers,
        max_delete=defaults.max_delete,
        checksum=defaults.checksum,
    )
    result = run(service, profile)
    assert result.profile == profile
    assert (dst / "content.txt").read_bytes() == b"real upstream defaults"
    assert TransferService(config).profiles() == (profile,)
    assert Path(binding.path).read_bytes() == original
    assert config.repository.active() == binding


def wait(service, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = service.poll()
        if result and not result.state.active:
            return result
        time.sleep(0.03)
    service.cancel.set()
    service.poll()
    pytest.fail("Real transfer did not finish within its test deadline")


def run(service, profile):
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW, review
    service.execute(review.run_id, confirmed=True)
    result = wait(service)
    assert result.state == TransferState.SUCCEEDED, result
    return result


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_transfer_matrix(configs, monkeypatch, source, mode):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    first, second, third = (root / p for p in ("first", "second", "third"))
    for path in (first, second, third):
        path.mkdir()
    remotes.begin("upload", "alias", {"remote": str(second)})
    remotes.begin("other", "alias", {"remote": str(third)})
    rows = remotes.list()
    upload = next(r for r in rows if r.name == "upload")
    other = next(r for r in rows if r.name == "other")
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    service = TransferService(config)
    payload = b"transfer matrix exact content\n" * 200
    (first / "one.txt").write_bytes(payload)
    (first / "excluded.tmp").write_bytes(b"exclude")
    profile = replace(
        TransferProfile.new(
            binding.config_id,
            "matrix",
            Endpoint(str(first)),
            Endpoint("", upload.remote_id),
        ),
        excludes=("*.tmp",),
        checksum=True,
    )
    result = run(service, profile)
    assert (second / "one.txt").read_bytes() == payload
    assert not (second / "excluded.tmp").exists()
    assert result.metrics.bytes == len(payload)
    assert result.metrics.errors == 0
    assert result.metrics.transfers == 1
    with pytest.raises(OperationError, match=Issue.REMOTE_DELETE_PROFILE):
        remotes.basic("delete", upload)
    remote_copy = replace(
        profile,
        source=Endpoint("", upload.remote_id),
        destination=Endpoint("", other.remote_id),
    )
    run(service, remote_copy)
    assert (third / "one.txt").read_bytes() == payload
    download = root / "download"
    run(
        service,
        replace(
            profile,
            source=Endpoint("", other.remote_id),
            destination=Endpoint(str(download)),
        ),
    )
    assert (download / "one.txt").read_bytes() == payload
    move = replace(
        profile,
        source=Endpoint(str(download)),
        destination=Endpoint(str(root / "moved")),
        kind=TransferKind.MOVE,
    )
    service.save(move)
    service.preview(move.profile_id)
    review = wait(service)
    assert review.source_removals == 1
    assert (download / "one.txt").exists()
    service.execute(review.run_id, confirmed=True)
    assert wait(service).state == TransferState.SUCCEEDED
    assert not (download / "one.txt").exists()
    assert (root / "moved" / "one.txt").read_bytes() == payload
    assert Path(binding.path).read_bytes() == original
    assert config.repository.active().config_id == binding.config_id
    assert len(service.history()) == 8
    assert TransferService(config).profiles() == (move,)


@pytest.mark.integration
def test_real_sync_preview_limits_overwrites_backup_and_explicit_retry(
    configs, monkeypatch
):
    config, _, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    source, dest, backups = (root / p for p in ("input", "output", "versions"))
    source.mkdir()
    dest.mkdir()
    (source / "changed.txt").write_bytes(b"new larger payload")
    (dest / "changed.txt").write_bytes(b"old")
    (dest / "obsolete.txt").write_bytes(b"keep in backup")
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            config.verified_active().config_id,
            "sync",
            Endpoint(str(source)),
            Endpoint(str(dest)),
        ),
        kind=TransferKind.SYNC,
        max_delete=0,
        backup=Endpoint(str(backups)),
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.changed == 1 and review.removed == 1
    sizes = {
        entry.path: entry.size
        for entry in service.preview_page(
            review.run_id, PreviewQuery(kind=PreviewType.FILE)
        ).entries
    }
    assert sizes == {"changed.txt": 18, "obsolete.txt": 14}
    assert (dest / "obsolete.txt").exists()
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, confirmed=True)
    profile = replace(profile, max_delete=1)
    result = run(service, profile)
    assert (dest / "changed.txt").read_bytes() == b"new larger payload"
    assert not (dest / "obsolete.txt").exists()
    assert (backups / result.run_id / "changed.txt").read_bytes() == b"old"
    assert (backups / result.run_id / "obsolete.txt").read_bytes() == b"keep in backup"
    # Changing data is possible after preview. The actual max-delete cap remains
    # enforced by rclone even though the earlier report was safe to approve.
    service.preview(profile.profile_id)
    review = wait(service)
    for name in ("later-one", "later-two"):
        (dest / name).write_bytes(b"changed after dry-run")
    service.execute(review.run_id, confirmed=True)
    failure = wait(service)
    assert failure.state == TransferState.FAILED
    assert failure.exit_code != 0
    assert failure.metrics.errors > 0
    assert TransferDiagnostic(DiagnosticKind.COMMAND_FAILED) in failure.diagnostics
    assert TransferStore(config.repository.directory).history()[0] == failure
    assert service.review is None
    assert len(list(dest.iterdir())) >= 2


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_sync_unlimited_default_deletes_after_preview(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    src, dst = root / "sync-source", root / "sync-destination"
    src.mkdir()
    dst.mkdir()
    (src / "keep.txt").write_bytes(b"keep")
    (dst / "obsolete.txt").write_bytes(b"remove")
    (dst / "private.txt").write_bytes(b"excluded even though it matches *.txt")
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            binding.config_id, "unlimited sync", Endpoint(str(src)), Endpoint(str(dst))
        ),
        kind=TransferKind.SYNC,
        includes=("*.txt",),
        excludes=("private.txt",),
    )
    service.save(profile)
    # Reloading replaces the idle transfer owner. Continue with that owner;
    # the superseded service must remain unable to launch outside its guards.
    service = TransferService(config)
    assert service.profiles() == (profile,)
    assert config.guards.transfers is service
    assert profile.max_delete is None
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW and review.removed == 1
    assert {
        entry.path
        for entry in service.preview_page(
            review.run_id, PreviewQuery(kind=PreviewType.FILE)
        ).entries
    } == {"keep.txt", "obsolete.txt"}
    assert (dst / "obsolete.txt").exists()
    (dst / "added-after-preview.txt").write_bytes(b"also remove")
    service.execute(review.run_id, confirmed=True)
    result = wait(service)
    assert result.state == TransferState.SUCCEEDED
    assert result.metrics.deletes == 2
    assert sorted(p.name for p in dst.iterdir()) == ["keep.txt", "private.txt"]
    assert (
        dst / "private.txt"
    ).read_bytes() == b"excluded even though it matches *.txt"
    assert (dst / "keep.txt").read_bytes() == b"keep"
    assert (src / "keep.txt").read_bytes() == b"keep"
    assert Path(binding.path).read_bytes() == original


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_cancel_missing_credentials_and_review_invalidation(
    configs, monkeypatch, mode
):
    config, _, root = ready(
        configs, mode, ConfigSourceMode.MANAGED_PRIVATE, monkeypatch
    )
    src, dst = root / "src", root / "dst"
    src.mkdir()
    (src / "large.bin").write_bytes(b"x" * 65536)
    service = TransferService(config)
    profile = replace(
        TransferProfile.new(
            config.verified_active().config_id,
            "cancel",
            Endpoint(str(src)),
            Endpoint(str(dst)),
        ),
        bandwidth=1024,
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert not dst.exists()
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id)
    service.preview(profile.profile_id)
    review = wait(service)
    service.execute(review.run_id, confirmed=True)
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        service.preview(profile.profile_id)
    with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
        config.require_quiescent()
    service.cancel.set()
    result = wait(service)
    assert result.state == TransferState.CANCELLED
    assert service.process is None and (src / "large.bin").exists()
    assert service.history()[0].state == TransferState.CANCELLED
    if mode == ConfigProtectionMode.ENCRYPTED:
        config.secrets.delete(config.repository.active().credential)
        with pytest.raises(OperationError):
            service.preview(profile.profile_id)
        assert service.process is None
    else:
        service.preview(profile.profile_id)
        review = wait(service)
        path = Path(config.repository.active().path)
        path.write_bytes(path.read_bytes() + b"\n# changed\n")
        # Rewriting only comments preserves transfer semantics and the grant.
        started = service.execute(review.run_id, confirmed=True)
        assert started.state == TransferState.RUNNING and service.process is not None
        assert path.read_bytes().endswith(b"\n# changed\n")
        service.cancel.set()
        assert wait(service).state == TransferState.CANCELLED
        assert service.process is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_webdav_crypt_and_network_failure(configs, monkeypatch, mode, source):
    from remote_workflow_servers import writable_webdav

    config, remotes, root = ready(configs, mode, source, monkeypatch)
    src, backend, download = (
        root / name for name in ("plain-source", "webdav-content", "download")
    )
    src.mkdir()
    backend.mkdir()
    (src / "content.txt").write_bytes(b"private crypt content" * 100)
    status = [None]
    body_canary = b"plain-body-canary"
    with writable_webdav(
        backend, response_status=lambda: status[0], response_body=body_canary
    ) as fields:
        remotes.begin("web", "webdav", fields)
        remotes.begin(
            "vault",
            "crypt",
            {"remote": "web:encrypted", "password": "Disposable-content-password!"},
            acknowledge_crypt=True,
        )
        vault = next(r for r in remotes.list() if r.name == "vault")
        service = TransferService(config)
        p = TransferProfile.new(
            config.verified_active().config_id,
            "crypt",
            Endpoint(str(src)),
            Endpoint("", vault.remote_id),
        )
        run(service, p)
        files = [f for f in backend.rglob("*") if f.is_file()]
        assert files and all(
            b"private crypt content" not in f.read_bytes() for f in files
        )
        run(
            service,
            replace(p, source=p.destination, destination=Endpoint(str(download))),
        )
        assert (download / "content.txt").read_bytes() == (
            src / "content.txt"
        ).read_bytes()
        service.save(p)
        service.preview(p.profile_id)
        preview = wait(service)
        status[0] = 503
        service.execute(preview.run_id, confirmed=True)
        failed = wait(service)
        assert (
            failed.state == TransferState.FAILED
            and failed.issue == Issue.TRANSFER_FAILED
        )
        # An early filesystem/connection failure can precede rclone's final
        # statistics. Preserve unavailable counters instead of inventing zero.
        assert failed.exit_code != 0 and service.review is None
        assert failed.metrics.errors is None or failed.metrics.errors > 0
        assert TransferDiagnostic(DiagnosticKind.HTTP, 503) in failed.diagnostics
        assert TransferStore(config.repository.directory).history()[0] == failed
        assert fields["url"] not in repr(failed.diagnostics)
        assert "Disposable" not in repr(service.history())
        # A fresh preview may fail too; it retains its own error after retry.
        service.preview(p.profile_id)
        failed_preview = wait(service)
        assert failed_preview.preview and failed_preview.state == TransferState.FAILED
        assert (
            TransferDiagnostic(DiagnosticKind.HTTP, 503) in failed_preview.diagnostics
        )
        store = TransferStore(config.repository.directory)
        reopened = store.history()
        assert reopened[0] == failed_preview and failed in reopened
        assert body_canary not in store.path.read_bytes()
