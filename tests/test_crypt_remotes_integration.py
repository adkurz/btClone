"""Real crypt content, nested wrapper transactions and source/protection matrix."""

from pathlib import Path

import pytest
from remote_workflow_servers import writable_webdav

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.credentials import backend as credential_backend
from btclone.infrastructure.paths import prepare_private_directory


def ready(configs, mode, source, monkeypatch):
    service, root = configs
    tx = ConfigTransactions(service)
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        tx.create(
            None,
            source,
            mode,
            "Disposable-config-unlock!"
            if mode == ConfigProtectionMode.ENCRYPTED
            else None,
        )
    else:
        directory = root / "config-source"
        # Rclone creates a replacement file in this directory. Inherit the
        # fixture's private permissions across independent rclone saves.
        prepare_private_directory(directory)
        path = directory / "external ü.conf"
        write_private(
            path,
            b"[unrelated]\ntype = local\nunknown_field = preserve\ntoken = freshest-unrelated-token\n",
        )
        if source == ConfigSourceMode.RCLONE_DEFAULT:
            monkeypatch.setenv("RCLONE_CONFIG", str(path))
        service.accept(service.inspect(path, source, root).binding)
        if mode == ConfigProtectionMode.ENCRYPTED:
            tx.change_protection(mode, "Disposable-config-unlock!")
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext keyring access"),
        )
    return service, RemoteService(service), root


def selected(remotes, name):
    return next(r for r in remotes.list() if r.name == name)


def external_remote_change(remotes, route, name, parameters, **options):
    """Use an independent rclone writer on the active disposable configuration."""
    binding = remotes.service.repository.active()
    with remotes.controller(binding).running() as rc:
        result = rc.call(
            "config/" + route,
            {"name": name, "parameters": parameters, **options},
        )
    assert not result.get("State") and not result.get("Error")
    return Path(binding.path).read_bytes()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_crypt_nested_graph_modes_sources(configs, monkeypatch, mode, source):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("base", "local", {})
    target = root / "content"
    target.mkdir()
    remotes.begin(
        "vault",
        "crypt",
        {
            "remote": f"base:{target}",
            "password": "Disposable-crypt-key!",
            "password2": "Separate-crypt-salt!",
        },
        acknowledge_crypt=True,
    )
    remotes.begin("alias", "alias", {"remote": "vault:"})
    remotes.begin("chunks", "chunker", {"remote": "alias:", "chunk_size": "1MiB"})
    before = service.definitions(service.verified_active())
    original = Path(service.repository.active().path)
    assert remotes.dependents(selected(remotes, "base")) == ("alias", "chunks", "vault")
    with pytest.raises(OperationError) as blocked:
        remotes.basic("delete", selected(remotes, "base"))
    assert blocked.value.issue == Issue.REMOTE_DEPENDENCY
    with pytest.raises(OperationError) as blocked:
        remotes.begin(
            "vault", "crypt", {"password": "changed"}, selected(remotes, "vault")
        )
    assert blocked.value.issue == Issue.REMOTE_CRYPT_CONFIRM
    source_file = root / "plain.txt"
    content = b"Crypt plaintext must never appear in the backend content.\n" * 100
    source_file.write_bytes(content)
    command(
        service.context(service.verified_active()),
        ("copyto", str(source_file), "vault:file.txt", "--retries", "1"),
        service.cancel,
    )
    files = [p for p in target.iterdir() if p.is_file()]
    assert len(files) == 1 and files[0].name != "file.txt"
    encrypted = files[0].read_bytes()
    assert encrypted.startswith(b"RCLONE\x00\x00") and content not in encrypted
    assert (
        command(
            service.context(service.verified_active()),
            ("cat", "vault:file.txt"),
            service.cancel,
        )
        == content
    )
    assert (
        connection(remotes, selected(remotes, "vault")).state == ConnectionState.SUCCESS
    )
    remotes.basic("duplicate", selected(remotes, "vault"), "vault-copy")
    assert (
        service.definitions(service.verified_active())["vault-copy"] == before["vault"]
    )
    identity = selected(remotes, "base").remote_id
    remotes.basic("rename", selected(remotes, "base"), "renamed")
    after = service.definitions(service.verified_active())
    assert after["vault"]["remote"] == f"renamed:{target}"
    assert after["vault-copy"]["remote"] == f"renamed:{target}"
    assert after["vault"]["password"] == before["vault"]["password"]
    assert selected(remotes, "renamed").remote_id == identity
    assert after.get("unrelated") == before.get("unrelated")
    assert service.repository.active().observation.protection == mode
    assert service.repository.active().path == str(original)
    assert (
        command(
            service.context(service.verified_active()),
            ("cat", "vault:file.txt"),
            service.cancel,
        )
        == content
    )
    # The explicit conversion needs the vault; preserve approved location inputs.
    monkeypatch.setattr(
        "btclone.infrastructure.credentials.backend", credential_backend
    )
    ConfigTransactions(service).change_protection(
        ConfigProtectionMode.ENCRYPTED
        if mode == ConfigProtectionMode.PLAINTEXT
        else ConfigProtectionMode.PLAINTEXT,
        "Conversion-unlock!" if mode == ConfigProtectionMode.PLAINTEXT else None,
    )
    assert service.definitions(service.verified_active())["vault"] == after["vault"]
    assert files[0].read_bytes() == encrypted
    assert (
        command(
            service.context(service.verified_active()),
            ("cat", "vault:file.txt"),
            service.cancel,
        )
        == content
    )
    remotes.begin(
        "vault",
        "crypt",
        {"password": "Wrong-crypt-password!"},
        selected(remotes, "vault"),
        acknowledge_crypt=True,
    )
    with pytest.raises(OperationError):
        command(
            service.context(service.verified_active()),
            ("cat", "vault:file.txt", "--retries", "1"),
            service.cancel,
        )
    assert files[0].read_bytes() == encrypted


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_crypt_over_real_writable_webdav(configs, monkeypatch, mode):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    content_root = root / "webdav"
    content_root.mkdir()
    with writable_webdav(content_root) as params:
        remotes.begin("web", "webdav", params)
        remotes.begin(
            "vault",
            "crypt",
            {
                "remote": "web:encrypted",
                "password": "WebDAV-crypt-password!",
                "password2": "WebDAV-crypt-salt!",
            },
            acknowledge_crypt=True,
        )
        source = root / "source.txt"
        content = b"WebDAV fixture encrypted content.\n" * 50
        source.write_bytes(content)
        command(
            service.context(service.verified_active()),
            ("copyto", str(source), "vault:secret.txt", "--retries", "1"),
            service.cancel,
        )
        files = [p for p in content_root.rglob("*") if p.is_file()]
        assert len(files) == 1 and files[0].name != "secret.txt"
        assert (
            files[0].read_bytes().startswith(b"RCLONE\x00\x00")
            and content not in files[0].read_bytes()
        )
        assert (
            command(
                service.context(service.verified_active()),
                ("cat", "vault:secret.txt"),
                service.cancel,
            )
            == content
        )
