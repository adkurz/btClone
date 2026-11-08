"""Larger configuration storage stays bounded and supports verified disposal."""

from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import LIMIT, digest, read, write_private
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.paths import prepare_directory


def test_config_above_old_limit_can_be_written_read_and_safely_removed(workspace):
    prepare_directory(workspace)
    path = workspace / "large.conf"
    data = b"[local]\ntype = local\n#" + b"x" * (17 * 1024 * 1024)
    write_private(path, data)
    assert read(path) == data
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        dispose_leaf(path, expected_sha256="0" * 64)
    assert read(path) == data
    dispose_leaf(path, expected_sha256=digest(data))
    assert not path.exists()


def test_config_above_256_mib_is_preserved_without_reading_or_deleting(workspace):
    prepare_directory(workspace)
    path = workspace / "oversized.conf"
    assert LIMIT == 256 * 1024 * 1024
    with path.open("wb") as stream:
        stream.truncate(LIMIT + 1)
    with pytest.raises(OperationError, match=Issue.CONFIG_INVALID):
        read(path)
    with pytest.raises(OperationError, match=Issue.CLEANUP):
        dispose_leaf(path, expected_sha256="0" * 64)
    assert path.stat().st_size == LIMIT + 1


def test_database_above_256_mib_is_preserved_before_sqlite_opens(
    workspace, monkeypatch
):
    prepare_directory(workspace)
    path = workspace / "configurations.sqlite3"
    size = 256 * 1024 * 1024 + 1
    with path.open("wb") as stream:
        stream.write(b"preserved")
        stream.truncate(size)

    def unexpected_open(*args, **kwargs):
        pytest.fail("Oversized metadata must be rejected before SQLite opens it")

    monkeypatch.setattr(
        "btclone.infrastructure.config_repository.sqlite3.connect", unexpected_open
    )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        ConfigRepository(workspace)
    assert path.stat().st_size == size
    with path.open("rb") as stream:
        assert stream.read(9) == b"preserved"


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_large_rc_config_round_trip_and_restart(
    configs, monkeypatch, mode, source
):
    service, _, _ = ready(configs, mode, source, monkeypatch)
    binding = service.verified_active()
    value = "x" * (17 * 1024 * 1024)
    with ConfigController(
        service.context(binding),
        service.repository.directory / "config-runtime",
        service.cancel,
    ).running() as controller:
        controller.call(
            "config/create",
            {
                "name": "large",
                "type": "local",
                "parameters": {"preserved_large_field": value},
                "opt": {"noObscure": True, "nonInteractive": True, "noOutput": True},
            },
        )
        assert controller.definitions()["large"]["preserved_large_field"] == value
    assert Path(binding.path).stat().st_size > 16 * 1024 * 1024
    # The direct adapter write has not updated the manager's confirmed revision.
    assert service.reload(startup=True).state == ConfigState.CHANGED
    assert service.repository.active() == binding
    assert service.reload().state == ConfigState.READY
    view = service.reload(startup=True)
    assert view.state == ConfigState.READY
    assert view.binding.config_id == binding.config_id
    assert view.binding.observation.protection == mode
    assert view.binding.credential == binding.credential
    assert service.definitions(view.binding)["large"]["preserved_large_field"] == value
