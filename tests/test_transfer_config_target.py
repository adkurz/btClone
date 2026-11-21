"""Linked configurations protect their physical storage in every transfer role."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import run, wait
from transfer_link_helpers import junction, require_junction_traversal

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
from btclone.infrastructure.config_environment import location_context
from btclone.infrastructure.config_files import observe, write_private


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_linked_configuration_target_blocks_save_preview_and_execution(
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
            "physical config guard",
            Endpoint(str(src)),
            Endpoint(str(dst)),
        )
        launch = MagicMock(side_effect=AssertionError("Unsafe transfer child"))
        with monkeypatch.context() as guard:
            guard.setattr(transfer_process.TransferProcess, "start", launch)
            for kind in TransferKind:
                for wrapped in (False, True):
                    unsafe = (
                        Endpoint("", row.remote_id)
                        if wrapped
                        else Endpoint(str(physical))
                    )
                    for role in ("source", "destination", "backup"):
                        candidate = replace(profile, kind=kind)
                        if role == "backup":
                            candidate = replace(
                                candidate,
                                destination=(
                                    Endpoint("safe-output", row.remote_id)
                                    if wrapped
                                    else Endpoint(str(physical / "safe-output"))
                                ),
                            )
                        candidate = replace(candidate, **{role: unsafe})
                        saved = service.profiles()
                        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                            service.save(candidate)
                        assert service.profiles() == saved
                        # Existing saved profiles receive the same fresh preflight.
                        service.store.save(candidate)
                        history = service.history()
                        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                            service.preview(candidate.profile_id)
                        failure, *older = service.history()
                        assert tuple(older) == history
                        assert failure.profile == candidate and failure.preview
                        assert failure.state == TransferState.FAILED
                        assert failure.issue == Issue.TRANSFER_INPUT
                        assert failure.finished_at and failure.exit_code is None
                        assert not service.active()
            launch.assert_not_called()

        for role, kind in zip(
            ("source", "destination", "backup"),
            (TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC),
            strict=True,
        ):
            service.save(profile)
            service.preview(profile.profile_id)
            review = wait(service)
            candidate = replace(profile, kind=kind, **{role: Endpoint(str(actual))})
            service.store.save(candidate)
            history = service.history()
            with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
                service.execute(review.run_id, confirmed=True)
            # A changed saved profile revokes review before any new path launch.
            interrupted = replace(
                history[0],
                state=TransferState.INTERRUPTED,
                issue=Issue.TRANSFER_REVIEW,
            )
            assert service.history() == (interrupted, *history[1:])
            assert service.poll() == interrupted
            assert service.review is None
            assert not service.active()

        # Protect the file, not every sibling directory: linked configuration
        # management and a real safe copy must remain usable without relocation.
        safe = replace(profile, destination=Endpoint(str(physical / "safe-output")))
        result = run(service, safe)
        assert result.profile == safe
        assert (
            physical / "safe-output" / "payload.txt"
        ).read_bytes() == b"safe sibling exact bytes"
        assert not (physical / "safe-output" / "active.conf").exists()
        assert approved.read_bytes() == original
        assert config.verified_active() == binding
        assert (src / "payload.txt").read_bytes() == b"safe sibling exact bytes"
        service.save(profile)
        service.preview(profile.profile_id)
        review = wait(service)

    # The approved junction path now resolves elsewhere. The reviewed copy
    # can run against the live file because its endpoints are still safe.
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
        service.save(safe)
        service.preview(safe.profile_id)
        review = wait(service)
        assert review.state == TransferState.REVIEW

    # If the new physical target is inside the reviewed destination, the
    # launch must protect it even though the approved junction path is unchanged.
    destination = physical / "safe-output"
    protected = destination / target.name
    write_private(protected, original)
    with junction(link, destination), monkeypatch.context() as guard:
        guard.setattr(transfer_process.TransferProcess, "start", launch)
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            service.execute(review.run_id, confirmed=True)
        launch.assert_not_called()
        assert not service.active() and service.review is None
        assert config.repository.active() == current
    assert (
        target.read_bytes()
        == changed_config.read_bytes()
        == protected.read_bytes()
        == original
    )
