"""Real same-mode configuration reads reject wrapped Windows namespace paths."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from test_crypt_remotes_integration import external_remote_change, ready, selected
from test_transfers_integration import run, wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.infrastructure import transfer_process


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_inline_local_alias_blocks_an_already_saved_transfer(
    configs, monkeypatch, source, mode
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    data, output = root / "data", root / "output"
    data.mkdir()
    payload = data / "sample.txt"
    payload.write_bytes(b"ordinary inline-local payload")
    remotes.begin("inline-local", "alias", {"remote": f":local:{data.as_posix()}"})
    remotes.begin("nested-alias", "alias", {"remote": "inline-local:"})
    row = selected(remotes, "nested-alias")
    service = TransferService(config)
    profile = TransferProfile.new(
        row.config_id,
        "Inline local path",
        Endpoint("", row.remote_id),
        Endpoint(str(output)),
    )
    live = Path(config.verified_active().path)

    service.save(profile)
    service.start(profile.profile_id)
    assert wait(service).state == TransferState.SUCCEEDED
    assert (output / payload.name).read_bytes() == payload.read_bytes()

    contents = external_remote_change(
        remotes,
        "update",
        "inline-local",
        {"remote": f":local,nounc='true':{live.parent.as_posix()}"},
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        service.save(profile)
    launch = MagicMock(side_effect=AssertionError("Unsafe transfer child"))
    monkeypatch.setattr(transfer_process.TransferProcess, "start", launch)
    for action in (service.preview, service.start):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            action(profile.profile_id)
        failure = service.history()[0]
        assert failure.state == TransferState.FAILED and failure.exit_code is None
    launch.assert_not_called()
    assert live.read_bytes() == contents
    assert list(output.iterdir()) == [output / payload.name]


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_wrapped_namespace_blocks_save_existing_preview_and_changed_review(
    configs, monkeypatch, source, mode
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    data, output = root / "data", root / "output"
    data.mkdir()
    payload = data / "payload.txt"
    payload.write_bytes(b"ordinary alias payload")
    remotes.begin("guarded", "alias", {"remote": str(data)})
    remotes.begin("nested-guard", "alias", {"remote": "guarded:"})
    row = next(r for r in remotes.list() if r.name == "nested-guard")
    binding = config.verified_active()
    path = Path(binding.path)
    service = TransferService(config)
    profile = TransferProfile.new(
        binding.config_id,
        "namespace guard",
        Endpoint("", row.remote_id),
        Endpoint(str(output)),
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW

    def retarget(value):
        # Model an independent rclone edit, then explicitly reload the same source.
        current = config.verified_active()
        with remotes.controller(current).running() as rc:
            rc.call(
                "config/update",
                {
                    "name": "guarded",
                    "parameters": {"remote": value},
                    "opt": {"nonInteractive": True, "noObscure": True},
                },
            )
        config.reload()

    retarget("\\\\?\\" + str(path.parent))
    expected_bytes = path.read_bytes()
    changed = config.verified_active()
    launch = MagicMock(side_effect=AssertionError("Unsafe transfer child"))
    with monkeypatch.context() as guard:
        guard.setattr(transfer_process.TransferProcess, "start", launch)
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            service.execute(review.run_id, confirmed=True)
        failure, prior = service.history()[:2]
        assert (
            failure.state == TransferState.FAILED
            and failure.issue == Issue.TRANSFER_INPUT
        )
        assert not failure.preview and failure.exit_code is None
        assert prior == review
        assert service.review is None and not service.active()

        for role in ("source", "destination", "backup"):
            candidate = replace(
                profile, source=Endpoint(str(data)), destination=Endpoint(str(output))
            )
            if role == "backup":
                candidate = replace(
                    candidate, destination=Endpoint("output", row.remote_id)
                )
            candidate = replace(
                candidate,
                **{
                    role: Endpoint(
                        "versions" if role == "backup" else "", row.remote_id
                    )
                },
            )
            saved = service.profiles()
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                service.save(candidate)
            assert service.profiles() == saved
            # Persist directly to model a profile accepted before this correction.
            service.store.save(candidate)
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                service.preview(candidate.profile_id)
            failure = service.history()[0]
            assert failure.state == TransferState.FAILED
            assert failure.issue == Issue.TRANSFER_INPUT and failure.preview
            assert failure.finished_at and not service.active()
        launch.assert_not_called()

    assert not output.exists()
    assert path.read_bytes() == expected_bytes
    assert config.verified_active() == changed
    assert payload.read_bytes() == b"ordinary alias payload"

    # An ordinary disjoint alias remains usable, including a real mutating copy.
    retarget(str(data))
    expected_bytes = path.read_bytes()
    result = run(service, profile)
    assert result.state == TransferState.SUCCEEDED
    assert (output / payload.name).read_bytes() == payload.read_bytes()
    assert path.read_bytes() == expected_bytes
    current = config.verified_active()
    assert current.config_id == binding.config_id and current.path == binding.path
    assert current.credential == binding.credential and current.source == source
