"""Exercise the actual rclone picker without a mounted drive or cloud data."""

import pytest
from remote_workflow_servers import writable_webdav
from test_crypt_remotes_integration import ready, selected

from btclone.application.remote_browsing import DirectorySession
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError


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
