"""Real WebDAV roots cannot place transfer writes or backups inside the source."""

from dataclasses import replace
from pathlib import Path

import pytest
from remote_workflow_servers import writable_webdav
from test_crypt_remotes_integration import ready
from test_transfers_integration import run, wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_overlapping_webdav_roots_block_save_preview_and_execution(
    configs, monkeypatch, source, mode
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    backend = root / "webdav"
    child = backend / "parent" / "child"
    child.mkdir(parents=True)
    payload = b"overlap regression exact payload"
    (child / "source-data.txt").write_bytes(payload)
    (child / "versions").mkdir()
    with writable_webdav(backend) as fields:
        remotes.begin("outer", "webdav", dict(fields, url=fields["url"] + "parent/"))
        remotes.begin(
            "inner", "webdav", dict(fields, url=fields["url"] + "parent/child/")
        )
        rows = {r.name: r for r in remotes.list()}
        binding = config.verified_active()
        original = Path(binding.path).read_bytes()
        service = TransferService(config)
        profile = TransferProfile.new(
            binding.config_id,
            "overlap",
            Endpoint("", rows["outer"].remote_id),
            Endpoint("", rows["inner"].remote_id),
        )
        with monkeypatch.context() as guard:
            guard.setattr(
                "btclone.infrastructure.transfer_process.TransferProcess.start",
                lambda *a, **kw: pytest.fail("Unsafe transfer launched a child"),
            )
            for kind in TransferKind:
                for suffix in ("", "child"):
                    unsafe = replace(
                        profile,
                        source=Endpoint(suffix, rows["outer"].remote_id),
                        kind=kind,
                        max_delete=-1,
                    )
                    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                        service.save(unsafe)
                    assert not service.profiles()
                    # Existing persisted profiles must be checked before launch too.
                    service.store.save(unsafe)
                    previous = service.history()
                    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                        service.preview(unsafe.profile_id)
                    assert not service.active() and service.review is None
                    failed, *retained = service.history()
                    assert tuple(retained) == previous
                    assert failed.profile == unsafe and failed.preview
                    assert failed.state == TransferState.FAILED
                    assert failed.issue == Issue.TRANSFER_INPUT and failed.finished_at
                    assert failed.exit_code is None
                    assert (
                        failed.source == failed.destination == failed.config_path == ""
                    )
                    service.delete(unsafe.profile_id)
            unsafe = replace(
                profile,
                source=Endpoint("child/versions", rows["outer"].remote_id),
                destination=Endpoint("output", rows["inner"].remote_id),
                backup=Endpoint("versions", rows["inner"].remote_id),
            )
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                service.save(unsafe)

        # Sibling paths on the same server remain usable across different roots.
        for kind in (TransferKind.COPY, TransferKind.SYNC):
            src = backend / "parent" / ("safe-source-" + kind.value)
            src.mkdir()
            (src / "payload.txt").write_bytes(payload)
            safe = replace(
                profile,
                source=Endpoint(src.name, rows["outer"].remote_id),
                destination=Endpoint(
                    "safe-output-" + kind.value, rows["inner"].remote_id
                ),
                kind=kind,
            )
            result = run(service, safe)
            assert (
                child / ("safe-output-" + kind.value) / "payload.txt"
            ).read_bytes() == payload
            assert (src / "payload.txt").exists() == (kind != TransferKind.MOVE)
            assert result.state == TransferState.SUCCEEDED

        service.preview(safe.profile_id)
        review = wait(service)
        assert review.state == TransferState.REVIEW
        service.store.save(replace(safe, source=Endpoint("", rows["outer"].remote_id)))
        # Editing a reviewed profile revokes its immutable review before launch.
        with monkeypatch.context() as guard:
            guard.setattr(
                "btclone.infrastructure.transfer_process.TransferProcess.start",
                lambda *a, **kw: pytest.fail("Changed review launched a child"),
            )
            with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
                service.execute(review.run_id, confirmed=True)
        assert not service.active() and service.review is None
        assert Path(binding.path).read_bytes() == original
        assert (child / "source-data.txt").read_bytes() == payload
        assert not list((child / "versions").iterdir())
