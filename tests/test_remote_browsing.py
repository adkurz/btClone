"""Exercise the actual rclone picker without a mounted drive or cloud data."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from remote_servers import sftp
from remote_workflow_servers import ListingPause, writable_webdav
from test_crypt_remotes_integration import external_remote_change, ready, selected

from btclone.application.remote_browsing import DirectorySession
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.remote_connection import ConnectionFailure


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_stop_blocked_listing_releases_worker_before_webdav_responds(
    configs, monkeypatch, mode
):
    _, remotes, root = ready(configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch)
    location = root / "webdav"
    (location / "visible").mkdir(parents=True)
    pause = ListingPause()

    with (
        writable_webdav(location, pause=pause) as parameters,
        ThreadPoolExecutor(max_workers=1) as worker,
    ):
        remotes.begin("web", "webdav", parameters)
        session = DirectorySession(remotes, selected(remotes, "web"))
        try:
            assert worker.submit(session.read, "").result(16).names == ("visible",)
            controller = session.rc
            pause.enabled.set()
            pending = worker.submit(session.read, "", refresh=True)
            assert pause.entered.wait(5)
            session.cancel.set()
            with pytest.raises(OperationError) as failure:
                pending.result(timeout=2)
            assert failure.value.issue == Issue.CANCELLED
            assert worker.submit(controller.process.poll).result(1) is not None
            assert session.rc is None and not session.cache.entries
            assert not list(controller.directory.glob("*.auth"))
            pause.enabled.clear()
            pause.release.set()
            session.cancel.clear()
            (location / "later").mkdir()
            assert worker.submit(session.read, "").result(16).names == (
                "later",
                "visible",
            )
            worker.submit(session.verify_selection).result(16)
        finally:
            pause.release.set()
            worker.submit(session.close).result(16)


@pytest.mark.integration
def test_picker_recovers_after_repeated_listing_errors(configs, monkeypatch):
    """Repeated failures must not fill the controller's Windows stderr pipe."""
    _, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    location = root / "picker"
    (location / "visible").mkdir(parents=True)
    remotes.begin("picker", "alias", {"remote": str(location)})
    session = DirectorySession(remotes, selected(remotes, "picker"))
    try:
        assert session.read("").names == ("visible",)
        controller = session.rc
        for index in range(50):
            with pytest.raises(ConnectionFailure):
                session.read(f"missing-{index}")
        (location / "later").mkdir()
        assert session.read("", refresh=True).names == ("later", "visible")
        assert session.rc is controller
    finally:
        session.close()


@pytest.mark.integration
def test_sftp_shell_detection_does_not_invalidate_picker(configs, monkeypatch):
    service, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    with sftp(root) as (fields, _known):
        remotes.begin("sshbase", "sftp", fields)
        (root / "server-content" / "visible").mkdir()
        session = DirectorySession(remotes, selected(remotes, "sshbase"))
        try:
            assert session.read("").names == ("visible",)
            assert service.definitions(service.verified_active())["sshbase"][
                "shell_type"
            ]
            session.verify_selection()
        finally:
            session.close()


@pytest.mark.integration
@pytest.mark.parametrize(
    "mode,indirect",
    [(ConfigProtectionMode.PLAINTEXT, False), (ConfigProtectionMode.ENCRYPTED, True)],
)
def test_picker_rejects_retargeted_filesystem(configs, monkeypatch, mode, indirect):
    """A running rclone can reload config/dump but keep the old filesystem."""
    _, remotes, root = ready(configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch)
    old, new = root / "old", root / "new"
    (old / "first").mkdir(parents=True)
    (new / "second").mkdir(parents=True)
    remotes.begin("base", "alias", {"remote": str(old)})
    if indirect:
        remotes.begin("wrapper", "alias", {"remote": "base:"})
    name = "wrapper" if indirect else "base"
    session = DirectorySession(remotes, selected(remotes, name))
    try:
        assert session.read("").names == ("first",)
        external_remote_change(remotes, "update", "base", {"remote": str(new)})
        with pytest.raises(OperationError) as error:
            session.create("", "unexpected")
        assert error.value.issue == Issue.REMOTE_STALE
        assert not any((path / "unexpected").exists() for path in (old, new))
        for refresh in (False, True):
            with pytest.raises(OperationError) as error:
                session.read("", refresh=refresh)
            assert error.value.issue == Issue.REMOTE_STALE
        assert not session.cache.entries
    finally:
        session.close()

    reopened = DirectorySession(remotes, selected(remotes, name))
    try:
        assert reopened.read("").names == ("second",)
        reopened.create("", "confirmed")
        assert (new / "confirmed").is_dir() and not (old / "confirmed").exists()
    finally:
        reopened.close()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_remote_directory_session(configs, monkeypatch, mode, source):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    location = root / "directory picker"
    (location / "Übung" / "2026").mkdir(parents=True)
    (location / "file").write_bytes(b"not a directory")
    remotes.begin("picker", "alias", {"remote": str(location)})
    session = DirectorySession(remotes, selected(remotes, "picker"))
    try:
        listing = session.read("")
        controller = session.rc
        assert listing.names == ("Übung",) and listing.can_create
        assert session.read("Übung").names == ("2026",)
        assert not session.read("Übung/2026").names
        (location / "External").mkdir()
        assert session.read("") is listing
        assert session.read("", refresh=True).names == ("External", "Übung")
        assert session.create("Übung", "Änderungen").names == ("2026", "Änderungen")
        assert (location / "Übung" / "Änderungen").is_dir()
        with pytest.raises(FileExistsError):
            session.create("Übung", "Änderungen")
        with pytest.raises(OperationError):
            session.create("", "../outside")
        assert not (root / "outside").exists()
        assert session.rc is controller
        session.cancel.set()
        with pytest.raises(OperationError) as error:
            session.read("")
        assert error.value.issue == Issue.CANCELLED
    finally:
        session.close()
    assert controller.process.poll() is not None
    assert not session.cache.entries
    assert service.verified_active().observation.protection == mode


@pytest.mark.integration
def test_directory_creation_through_crypt_on_webdav(configs, monkeypatch):
    _, remotes, root = ready(
        configs,
        ConfigProtectionMode.ENCRYPTED,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    location = root / "webdav"
    (location / "encrypted").mkdir(parents=True)
    with writable_webdav(location) as parameters:
        remotes.begin("web", "webdav", parameters)
        remotes.begin(
            "vault",
            "crypt",
            {"remote": "web:encrypted", "password": "Disposable-test-only!"},
        )
        session = DirectorySession(remotes, selected(remotes, "vault"))
        try:
            assert session.read("").names == ()
            assert session.create("", "Private").names == ("Private",)
            assert session.create("Private", "2026").names == ("2026",)
            assert not session.read("Private/2026").names
            children = list((location / "encrypted").rglob("*"))
            assert len(children) == 2 and all(path.is_dir() for path in children)
            assert not {"Private", "2026"}.intersection(path.name for path in children)
        finally:
            session.close()
