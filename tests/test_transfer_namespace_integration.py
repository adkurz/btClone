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
from btclone.infrastructure.config_runtime import command


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("backend", ["combine", "union", "hasher"])
def test_wrapped_mount_cache_rechecked_at_save_preview_and_run(
    configs, monkeypatch, source, mode, backend
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    data, spare, output = (root / name for name in ("data files", "spare", "output"))
    data.mkdir()
    spare.mkdir()
    payload = data / "sample.txt"
    payload.write_bytes(b"ordinary wrapped payload")
    cache = config.repository.directory / "mount-cache"

    def parameters(path):
        if backend == "hasher":
            return {"remote": path.as_posix(), "max_age": "0"}
        if backend == "combine":
            upstreams = f'"Data Files={path.as_posix()}" "spare={spare.as_posix()}"'
        else:
            upstreams = f'"{path.as_posix()}:ro" "{spare.as_posix()}:writeback"'
        return {"upstreams": upstreams}

    name = "wrapped-local"
    remotes.begin(name, backend, parameters(data))
    suffix = "Data Files" if backend == "combine" else ""
    row = selected(remotes, name)
    service = TransferService(config)
    profile = TransferProfile.new(
        row.config_id,
        "Wrapped local storage",
        Endpoint(suffix, row.remote_id),
        Endpoint(str(output)),
    )
    service.save(profile)
    service.start(profile.profile_id)
    assert wait(service).state == TransferState.SUCCEEDED
    assert (output / payload.name).read_bytes() == payload.read_bytes()

    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW
    contents = external_remote_change(remotes, "update", name, parameters(cache))
    launch = MagicMock(side_effect=AssertionError("Unsafe transfer child"))
    monkeypatch.setattr(transfer_process.TransferProcess, "start", launch)
    for attempt in (
        lambda: service.save(profile),
        lambda: service.execute(review.run_id, confirmed=True),
        lambda: service.preview(profile.profile_id),
        lambda: service.start(profile.profile_id),
    ):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            attempt()
    launch.assert_not_called()
    assert Path(config.verified_active().path).read_bytes() == contents
    assert list(output.iterdir()) == [output / payload.name]


@pytest.mark.integration
@pytest.mark.parametrize(
    "form",
    [
        "combine-child",
        "combine-root",
        "union-child",
        "alias-child",
        "alias-root",
        "local",
    ],
)
def test_encoded_local_path_cannot_redirect_to_a_mount_cache(
    configs, monkeypatch, form
):
    config, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    cache = config.repository.directory / "mount-cache"
    cache.mkdir(parents=True)
    (cache / "cached.txt").touch()
    (root / "ordinary").mkdir()
    spare = root / "spare"
    spare.mkdir()
    child = f"ordinary/．．/{cache.relative_to(root).as_posix()}"
    local = f":local,encoding=Raw:{root.as_posix()}"
    name = "encoded-storage"
    if form == "local":
        remotes.begin(name, "local", {"encoding": "Raw"})
        suffix = child
    elif form.startswith("alias-"):
        target, suffix = (
            (local, child) if form == "alias-child" else (f"{local}/{child}", "")
        )
        remotes.begin(name, "alias", {"remote": target})
    else:
        if form == "combine-child":
            upstreams, suffix = f'"branch={local}"', f"branch/{child}"
        elif form == "combine-root":
            upstreams, suffix = f'"branch={local}/{child}"', "branch"
        else:
            upstreams, suffix = f'"{local}" "{spare.as_posix()}"', child
        remotes.begin(name, form.split("-")[0], {"upstreams": upstreams})
    entries = command(
        config.context(config.verified_active()),
        ("lsf", name + ":" + suffix),
        config.cancel,
    )
    assert "cached.txt" in entries.decode("utf-8").splitlines()
    row = selected(remotes, name)
    transfer = TransferService(config)
    profile = TransferProfile.new(
        row.config_id,
        "Encoded local path",
        Endpoint(suffix, row.remote_id),
        Endpoint(str(root / "output")),
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        transfer.save(profile)
    assert not transfer.profiles()
    transfer.store.save(profile)
    launch = MagicMock(side_effect=AssertionError("Unsafe transfer child"))
    monkeypatch.setattr(transfer_process.TransferProcess, "start", launch)
    for action in (transfer.preview, transfer.start):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            action(profile.profile_id)
    launch.assert_not_called()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_inline_local_alias_rechecks_the_mount_cache_for_saved_transfers(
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
    cache = config.repository.directory / "mount-cache"

    service.save(profile)
    service.start(profile.profile_id)
    assert wait(service).state == TransferState.SUCCEEDED
    assert (output / payload.name).read_bytes() == payload.read_bytes()

    contents = external_remote_change(
        remotes,
        "update",
        "inline-local",
        {"remote": f":local,nounc='true':{cache.as_posix()}"},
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
    assert Path(config.verified_active().path).read_bytes() == contents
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
