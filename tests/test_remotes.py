"""Real Phase 4 CRUD through authenticated RC in both protection modes."""

import pytest

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.remote_testing import test_connection as connection
from rclone_manager.application.remotes import RemoteService
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import ConnectionState
from rclone_manager.infrastructure.config_files import write_private


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_crud_modes_sources(configs, monkeypatch, mode, source):
    service, root = configs
    tx = ConfigTransactions(service)
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        tx.create(
            None,
            source,
            mode,
            "Phase4-test-password-ä-123!"
            if mode == ConfigProtectionMode.ENCRYPTED
            else None,
        )
    else:
        path = root / "external ü original.conf"
        write_private(path, b"[untouched]\ntype = local\nunknown_field = unchanged\n")
        if source == ConfigSourceMode.RCLONE_DEFAULT:
            monkeypatch.setenv("RCLONE_CONFIG", str(path))
        service.accept(service.inspect(path, source, root).binding)
        if mode == ConfigProtectionMode.ENCRYPTED:
            tx.change_protection(mode, "Phase4-test-password-ä-123!")
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "rclone_manager.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext accessed keyring"),
        )
    remotes = RemoteService(service)
    providers = remotes.registry(service.verified_active())
    assert len(providers) >= 60 and {"local", "webdav", "sftp", "ftp", "crypt"} <= {
        p.name for p in providers
    }
    result = remotes.begin("created", "local", {"nounc": "true"})
    assert result.question is None
    created = next(r for r in result.remotes if r.name == "created")
    path = service.repository.active().path
    before = service.definitions(service.verified_active())
    changed = remotes.begin("created", "local", {"nounc": "false"}, created)
    created = next(r for r in changed.remotes if r.name == "created")
    assert service.definitions(service.verified_active())["created"]["nounc"] == "false"
    tested = connection(remotes, created, str(root))
    assert tested.state == ConnectionState.SUCCESS
    result = remotes.basic("duplicate", created, "duplicate")
    created = next(r for r in result.remotes if r.name == "created")
    copied = next(r for r in result.remotes if r.name == "duplicate")
    assert copied.remote_id != created.remote_id
    result = remotes.basic("rename", created, "renamed")
    renamed = next(r for r in result.remotes if r.name == "renamed")
    assert renamed.remote_id == created.remote_id
    assert RemoteService(service).list() == result.remotes
    remotes.basic("delete", renamed)
    assert service.repository.active().path == path
    assert service.repository.active().observation.protection == mode
    assert service.definitions(service.verified_active()).get(
        "untouched"
    ) == before.get("untouched")
    assert not service.repository.pending()


@pytest.mark.integration
def test_preserve_secrets_and_block_dependent_mutations(configs):
    service, root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    remotes = RemoteService(service)
    result = remotes.begin(
        "server",
        "webdav",
        {
            "url": "http://127.0.0.1:1/",
            "user": "fixture",
            "pass": "LongPlainPassword123456789",
        },
    )
    server = result.remotes[0]
    before = service.definitions(service.verified_active())
    assert before["server"]["pass"] != "LongPlainPassword123456789"
    assert "pass" not in remotes.editor(server).values
    result = remotes.begin(server.name, server.backend, {"vendor": "other"}, server)
    assert (
        service.definitions(service.verified_active())["server"]["pass"]
        == before["server"]["pass"]
    )
    with remotes.controller(service.verified_active()).running() as rc:
        rc.call(
            "config/create",
            {"name": "wrapper", "type": "alias", "parameters": {"remote": "server:"}},
        )
    service.reload()
    server = next(r for r in remotes.list() if r.name == "server")
    with pytest.raises(OperationError) as error:
        remotes.basic("delete", server)
    assert error.value.issue == Issue.REMOTE_DEPENDENCY
    assert not service.repository.pending()
