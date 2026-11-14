"""Validate local junctions and hardlinks to btClone configuration storage."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import run, wait
from transfer_link_helpers import junction

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure import transfer_process


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_junctions_block_save_existing_preview_and_late_execution(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    src, dst, backup, outside = (
        root / p for p in ("input", "output", "backup", "outside")
    )
    for directory in (src, dst, backup, outside):
        directory.mkdir()
    (src / "nested").mkdir()
    (src / "nested" / "content.txt").write_bytes(b"new payload")
    original = b"outside must survive"
    (outside / "content.txt").write_bytes(original)
    service = TransferService(config)
    binding = config.verified_active()
    config_bytes = Path(binding.path).read_bytes()
    profile = replace(
        TransferProfile.new(
            binding.config_id, "link safety", Endpoint(str(src)), Endpoint(str(dst))
        ),
        backup=Endpoint(str(backup)),
        max_delete=-1,
    )
    for kind in TransferKind:
        profile = replace(profile, kind=kind)
        # Validate every endpoint, including backups, even for existing profiles.
        for location in (src, dst, backup):
            with junction(location / "redirect", outside):
                before = service.profiles()
                with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                    service.save(profile)
                assert service.profiles() == before
                service.store.save(profile)
                history = service.history()
                with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                    service.preview(profile.profile_id)
                failure, *older = service.history()
                assert tuple(older) == history
                assert failure.profile == profile and failure.preview
                assert failure.state == TransferState.FAILED
                assert failure.issue == Issue.TRANSFER_INPUT and failure.finished_at
                assert not service.active()
        service.save(profile)
        service.preview(
            profile.profile_id,
            bisync_resync="default" if kind == TransferKind.BISYNC else "",
        )
        review = wait(service)
        with junction(dst / "nested", outside):
            history = service.history()
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                service.execute(review.run_id, confirmed=True)
            failure, *older = service.history()
            assert tuple(older) == history
            assert failure.profile == profile and not failure.preview
            assert failure.state == TransferState.FAILED
            assert failure.issue == Issue.TRANSFER_INPUT and failure.finished_at
            assert service.review is None
        assert (outside / "content.txt").read_bytes() == original
        assert (src / "nested" / "content.txt").read_bytes() == b"new payload"
    # Normal copy/move/sync and same-filesystem backups remain real and usable.
    # Keep operations independent. The separately recorded matched-destination
    # move dry-run report defect predates R1; it is not changed by this fix.
    for kind in (TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC):
        clean_destination = root / ("clean-" + kind.value)
        clean_destination.mkdir()
        (clean_destination / "nested").mkdir()
        (clean_destination / "nested" / "content.txt").write_bytes(b"old")
        result = run(
            service,
            replace(profile, kind=kind, destination=Endpoint(str(clean_destination))),
        )
        assert (
            clean_destination / "nested" / "content.txt"
        ).read_bytes() == b"new payload"
        assert (
            backup / result.run_id / "nested" / "content.txt"
        ).read_bytes() == b"old"
        assert result.profile.kind == kind
        if kind == TransferKind.MOVE:
            assert not (src / "nested" / "content.txt").exists()
            (src / "nested" / "content.txt").write_bytes(b"new payload")
    assert Path(binding.path).read_bytes() == config_bytes
    assert config.repository.active().config_id == binding.config_id


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_local_backend_link_options_and_final_launch_check(
    configs, monkeypatch, source, mode
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    src, dst = root / "input", root / "output"
    src.mkdir()
    dst.mkdir()
    (src / "content").write_bytes(b"safe")
    remotes.begin("local-base", "local", {"copy_links": "true"})
    remotes.begin("wrapped-source", "alias", {"remote": "local-base:" + str(src)})
    row = next(r for r in remotes.list() if r.name == "wrapped-source")
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    service = TransferService(config)
    profile = TransferProfile.new(
        binding.config_id, "wrapped", Endpoint("", row.remote_id), Endpoint(str(dst))
    )
    with junction(src / "private", config.repository.directory):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            service.save(profile)
        service.store.save(profile)
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            service.preview(profile.profile_id)
        (failure,) = service.history()
        assert failure.profile == profile and failure.preview
        assert failure.state == TransferState.FAILED
        assert failure.issue == Issue.TRANSFER_INPUT and failure.finished_at
        assert not service.active() and not tuple(dst.iterdir())
    assert Path(binding.path).read_bytes() == original
    # Inject a link after application preflight/durable intent, immediately before
    # the real process adapter. Neither preview nor execution may create a child.
    profile = replace(profile, source=Endpoint(str(src)))
    original_start = transfer_process.TransferProcess.start
    for preview in (True, False):
        if not preview:
            service.preview(profile.profile_id)
            review = wait(service)
        else:
            service.save(profile)
        popen = MagicMock(side_effect=AssertionError("Unsafe child launch"))

        def changed(process, *args, popen=popen):
            with (
                junction(dst / "redirect", config.repository.directory),
                monkeypatch.context() as launch_guard,
            ):
                launch_guard.setattr(transfer_process.subprocess, "Popen", popen)
                return original_start(process, *args)

        with monkeypatch.context() as guard:
            guard.setattr(transfer_process.TransferProcess, "start", changed)
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                if preview:
                    service.preview(profile.profile_id)
                else:
                    service.execute(review.run_id, confirmed=True)
            popen.assert_not_called()
        assert not service.active() and not tuple(dst.iterdir())
    assert Path(binding.path).read_bytes() == original


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_local_hardlinks_protect_only_owned_configuration(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    backup = Path(ConfigTransactions(config).backup().path)
    backup_bytes = backup.read_bytes()
    src, dst = root / "input", root / "output"
    src.mkdir()
    dst.mkdir()
    # A different name and extension in the transfer tree still identify the backup.
    alias = src / "payload.bin"
    alias.hardlink_to(backup)
    service = TransferService(config)
    profile = TransferProfile.new(
        binding.config_id, "Hardlink safety", Endpoint(str(src)), Endpoint(str(dst))
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        service.save(profile)
    service.store.save(profile)  # Previously saved profiles are checked as well.
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        service.preview(profile.profile_id)
    assert not tuple(dst.iterdir()) and not service.active()
    assert alias.samefile(backup)
    alias.unlink()

    ordinary = root / "ordinary.bin"
    ordinary.write_bytes(b"ordinary hardlink payload")
    alias.hardlink_to(ordinary)
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW

    # Add a destination alias after the review was revalidated. Only the
    # final process scan can catch it at this point.
    original_start = transfer_process.TransferProcess.start
    destination_alias = dst / alias.name
    popen = MagicMock(side_effect=AssertionError("Unsafe child launch"))

    def changed(process, *args):
        destination_alias.hardlink_to(backup)
        with monkeypatch.context() as launch_guard:
            launch_guard.setattr(transfer_process.subprocess, "Popen", popen)
            return original_start(process, *args)

    with monkeypatch.context() as guard:
        guard.setattr(transfer_process.TransferProcess, "start", changed)
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            service.execute(review.run_id, confirmed=True)
    popen.assert_not_called()
    assert destination_alias.samefile(backup)
    destination_alias.unlink()

    assert run(service, profile).state == TransferState.SUCCEEDED
    assert (dst / alias.name).read_bytes() == ordinary.read_bytes()
    assert alias.samefile(ordinary)
    assert backup.read_bytes() == backup_bytes
