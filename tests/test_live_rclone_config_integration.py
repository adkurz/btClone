"""Live RC setup writes and next-launch behavior against isolated rclone files."""

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from remote_workflow_servers import oauth_endpoint
from test_bisync_integration import configured
from test_crypt_remotes_integration import external_remote_change, ready, selected
from test_remote_oauth import browser_question, complete
from test_schedule_authority_integration import retarget, setup
from test_scheduling import NOW
from test_transfers_integration import wait

from btclone.application.mounts import MountService
from btclone.application.scheduling import Scheduler
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.domain.remotes import RemoteSetupError, SetupFailureReason
from btclone.domain.scheduling import OccurrenceState, ScheduleState
from btclone.domain.transfers import TransferState
from btclone.infrastructure.owned_files import held_file


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_startup_and_mutations_use_the_live_file(configs, monkeypatch, mode, source):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    original = selected(remotes, "disk")
    external_remote_change(remotes, "update", "disk", {"nounc": "true"})
    external_remote_change(remotes, "create", "external", {}, type="local")
    assert service.reload().remote_rows == remotes.list()
    result = remotes.begin("disk", "local", {"nounc": "true"}, original)
    assert "external" in {remote.name for remote in result.remotes}
    assert service.definitions(service.verified_active())["disk"]["nounc"] == "true"


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_create_rejects_remote_added_after_catalog_read(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    catalog = remotes.catalog()
    name = "existing-remote"
    assert name not in {row.name for row in catalog.remotes}
    before = external_remote_change(
        remotes, "create", name, {"nounc": "true"}, type="local"
    )
    original = selected(remotes, name)

    with pytest.raises(OperationError, match=Issue.REMOTE_NAME_EXISTS):
        remotes.begin(
            name,
            "memory",
            {},
            expected_config_id=catalog.config_id,
        )

    assert Path(service.verified_active().path).read_bytes() == before
    assert selected(remotes, name) == original
    created = remotes.begin(
        "another-remote", "local", {}, expected_config_id=catalog.config_id
    )
    assert {"another-remote", name} <= {remote.name for remote in created.remotes}


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_rename_and_copy_reject_occupied_destination(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    remotes.begin("original", "local", {})
    original = selected(remotes, "original")
    before = external_remote_change(
        remotes, "create", "occupied", {"nounc": "true"}, type="local"
    )
    path = Path(service.verified_active().path)

    for action in ("rename", "duplicate"):
        with pytest.raises(OperationError) as failure:
            remotes.basic(action, original, "occupied")
        assert failure.value.issue == Issue.REMOTE_NAME_EXISTS
        assert path.read_bytes() == before
    assert selected(remotes, "original").remote_id == original.remote_id


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("cancel", [False, True])
def test_oauth_configuration_is_visible_before_browser_completion(
    configs, monkeypatch, mode, cancel
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    live = Path(service.verified_active().path)
    before = live.read_bytes()
    with oauth_endpoint() as (endpoint, exchanges):
        question = browser_question(
            remotes,
            remotes.begin(
                "account",
                "dropbox",
                {
                    "client_id": "fixture-client-id",
                    "client_secret": "fixture-client-secret",
                    "auth_url": endpoint + "/authorize",
                    "token_url": endpoint + "/token",
                },
            ),
        )
        assert live.read_bytes() != before
        assert (
            service.definitions(service.verified_active())["account"]["type"]
            == "dropbox"
        )
        if cancel:
            assert remotes.abort().remotes == remotes.list()
            assert not exchanges
            assert (
                "token" not in service.definitions(service.verified_active())["account"]
            )
            remotes.basic("delete", selected(remotes, "account"))
            assert "account" not in {row.name for row in remotes.list()}
        else:
            result = complete(remotes, question)
            assert "account" in {row.name for row in result.remotes}
            assert len(exchanges) == 1
            assert service.definitions(service.verified_active())["account"]["token"]
        assert not (
            service.repository.directory / "config-transactions" / "remote-drafts"
        ).exists()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_enabled_schedule_uses_changed_remote_after_restart(
    configs, monkeypatch, source, mode
):
    _, service, remotes, config, _, original, changed = setup(
        configs, monkeypatch, source, mode
    )
    retarget(remotes, config, changed, "external")
    scheduler = Scheduler(service)
    run = scheduler.tick(NOW + timedelta(hours=2))
    assert run is not None and not run.preview and run.state == TransferState.RUNNING
    finished = wait(service)
    assert finished.state == TransferState.SUCCEEDED
    scheduler.advance(finished)
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    assert (changed / "active" / "payload.txt").read_bytes() == b"approved payload"
    assert not (changed / "active" / "valuable.txt").exists()
    assert not list((original / "active").iterdir())


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_copy_rename_and_delete_use_rclone_sections(configs, monkeypatch, mode):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    external_remote_change(
        remotes, "create", "12", {"unknown_field": "exact"}, type="local"
    )
    original = selected(remotes, "12")
    remotes.begin("alias", "alias", {"remote": "12:"})
    remotes.basic("duplicate", original, "copied")
    remotes.basic("rename", original, "renamed")
    rows = {row.name: row for row in remotes.list()}
    assert "12" not in rows
    assert rows["renamed"].remote_id == original.remote_id
    definitions = service.definitions(service.verified_active())
    assert (
        definitions["copied"]
        == definitions["renamed"]
        == {"type": "local", "unknown_field": "exact"}
    )
    assert definitions["alias"]["remote"] == "12:"
    remotes.basic("delete", rows["renamed"])
    assert "renamed" not in {row.name for row in remotes.list()}


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_bisync_runs_directly_with_retained_listings(configs, monkeypatch, mode):
    service, profile, first, second, _ = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    (first / "baseline.txt").write_text("from Path1", encoding="utf-8")
    initialized = service.start(profile.profile_id, bisync_resync="default")
    assert not initialized.preview
    assert wait(service).state == TransferState.SUCCEEDED
    (second / "update.txt").write_text("from Path2", encoding="utf-8")
    external_remote_change(service.remotes, "create", "outside", {}, type="local")
    started = service.start(profile.profile_id)
    assert not started.preview and not started.bisync_resync
    assert wait(service).state == TransferState.SUCCEEDED
    assert (first / "update.txt").read_text(encoding="utf-8") == "from Path2"


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_edit_surfaces_rclone_save_failure(configs, monkeypatch, mode, source):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {"nounc": "false"})
    row = selected(remotes, "disk")
    live = Path(service.verified_active().path)
    before = live.read_bytes()
    with held_file(live), pytest.raises(RemoteSetupError) as failure:
        remotes.begin("disk", "local", {"nounc": "true"}, row)
    assert failure.value.issue == Issue.CONFIG_ACCESS
    assert failure.value.reason == SetupFailureReason.CONFIG_SAVE
    assert live.read_bytes() == before
    assert service.definitions(service.verified_active())["disk"]["nounc"] == "false"
    assert remotes.setup is None

    remotes.begin("disk", "local", {"nounc": "true"}, row)
    assert service.definitions(service.verified_active())["disk"]["nounc"] == "true"


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_next_mount_uses_externally_changed_alias(configs, monkeypatch, mode):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    first, second = root / "first", root / "second"
    for directory in (first, second):
        directory.mkdir()
        (directory / "observed.txt").write_text(directory.name, encoding="utf-8")
    remotes.begin("mounted-alias", "alias", {"remote": str(first)})
    remote = selected(remotes, "mounted-alias")
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()), remote.config_id, remote.remote_id, "Live fixture"
    )
    mounts.save(profile)
    try:
        mounted = mounts.start(profile.profile_id)
        assert mounted.ready
        assert (Path(mounted.target + "\\") / "observed.txt").read_text(
            encoding="utf-8"
        ) == "first"
        assert (
            mounts.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
        external_remote_change(remotes, "update", remote.name, {"remote": str(second)})
        mounted = mounts.start(profile.profile_id)
        assert mounted.ready
        assert (Path(mounted.target + "\\") / "observed.txt").read_text(
            encoding="utf-8"
        ) == "second"
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)
