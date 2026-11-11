"""Command authority is explicit, revision-bound on review and durable on use."""

import sys
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from remote_workflow_servers import writable_webdav
from test_crypt_remotes_integration import ready, selected
from test_transfers_integration import run

from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.application.transfers import TransferService
from btclone.application.webdav_command import (
    inspect_command,
    require_command_trust,
    set_command_trust,
)
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.config_environment import operation_environment
from btclone.infrastructure.config_files import observe, write_private
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.remote_connection import ConnectionFailure


def test_scope_and_revocation_survive_reopen(unit_configs, monkeypatch):
    service, root = unit_configs
    path = root / "external.conf"
    write_private(path, b"[dav]\ntype = webdav\n")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        str(path),
        str(root),
        observe(path),
    )
    # A v2 database has no inherited command authorization.
    service.repository.save(binding, None)
    with service.repository.connect() as db:
        db.execute("DROP TABLE webdav_command_trust")
        db.execute("PRAGMA user_version=2")
    service.repository = ConfigRepository(service.repository.directory)
    assert service.repository.active() == binding
    fields = {"type": "webdav", "bearer_token_command": "private-command-canary"}
    monkeypatch.setattr(service, "definitions", lambda _: {"dav": fields})
    monkeypatch.setattr(service, "verified_active", lambda: binding)
    monkeypatch.setattr(
        "btclone.application.remote_operations.executable_lease",
        lambda *args: nullcontext(),
    )
    remotes = RemoteService(service)
    rows = remotes.list()
    with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
        require_command_trust(remotes, binding, rows, "dav", fields)
    offer = inspect_command(remotes, rows[0])
    fields["bearer_token_command"] += "-changed"
    with pytest.raises(OperationError, match=Issue.REMOTE_STALE):
        set_command_trust(remotes, offer, allow=True)
    fields["bearer_token_command"] = offer.command
    set_command_trust(remotes, offer, allow=True)
    assert offer.command.encode() not in service.repository.path.read_bytes()
    assert offer.command not in repr(offer)

    reopened = RemoteService(service)
    assert require_command_trust(reopened, binding, rows, "dav", fields)
    assert not require_command_trust(reopened, binding, rows, "dav", {"type": "webdav"})
    with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
        require_command_trust(
            reopened, replace(binding, cwd=str(root.parent)), rows, "dav", fields
        )
    fields["bearer_token_command"] += "-replacement"
    with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
        require_command_trust(reopened, binding, rows, "dav", fields)
    fields["bearer_token_command"] = offer.command
    set_command_trust(reopened, inspect_command(reopened, rows[0]), allow=False)
    with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
        require_command_trust(reopened, binding, rows, "dav", fields)


def test_inherited_command_overrides_do_not_enter_launch_environment(monkeypatch):
    backend = "RCLONE_WEBDAV_BEARER_TOKEN_COMMAND"
    remote = "RCLONE_CONFIG_DAV_BEARER_TOKEN_COMMAND"
    monkeypatch.setenv(backend, "external override")
    monkeypatch.setenv(remote, "external per-remote override")
    assert operation_environment(())[backend] == ""
    allowed = operation_environment((), allow_webdav_command=True)
    assert backend not in allowed and remote not in allowed


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_webdav_command_is_only_run_after_explicit_approval(
    configs, monkeypatch, mode, source
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    marker = root / "token-ran"
    script = root / "write token.py"
    token = "webdav-fixture-token"
    script.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nprint({token!r})\n",
        encoding="utf-8",
    )
    token_command = f'"{Path(sys.executable).as_posix()}" -I "{script.as_posix()}"'
    backend = root / "webdav"
    backend.mkdir()
    payload = b"authorized real WebDAV transfer"
    (backend / "file.txt").write_bytes(payload)
    with writable_webdav(backend, bearer_token=token) as fields:
        remotes.begin(
            "dav", "webdav", {**fields, "bearer_token_command": token_command}
        )
        remotes.begin("wrapped", "alias", {"remote": "dav:"})
        target = selected(remotes, "wrapped")
        direct = selected(remotes, "dav")
        binding = service.verified_active()
        path = Path(binding.path)
        original = path.read_bytes()
        offer = inspect_command(remotes, direct)
        assert not offer.trusted and offer.command == token_command
        with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
            connection(remotes, target)
        # The default child environment protects even a direct low-level RC
        # listing. Rclone must reach the server without running the command.
        with (
            remotes.controller(binding).running() as rc,
            pytest.raises(ConnectionFailure) as failure,
        ):
            rc.call("operations/list", {"fs": "dav:", "remote": ""})
        assert failure.value.state == ConnectionState.AUTHENTICATION
        transfers = TransferService(service)
        dst = root / "download"
        profile = TransferProfile.new(
            binding.config_id,
            "Bearer token",
            Endpoint("", target.remote_id),
            Endpoint(str(dst)),
        )
        transfers.save(profile)
        with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
            transfers.preview(profile.profile_id)
        assert not marker.exists() and path.read_bytes() == original

        set_command_trust(remotes, offer, allow=True)
        reopened = RemoteService(service)
        assert connection(reopened, target).state == ConnectionState.SUCCESS
        assert marker.exists() and path.read_bytes() == original
        marker.unlink()
        run(transfers, profile)
        assert marker.exists() and (dst / "file.txt").read_bytes() == payload
        assert path.read_bytes() == original

        marker.unlink()
        set_command_trust(reopened, inspect_command(reopened, direct), allow=False)
        with pytest.raises(OperationError, match=Issue.WEBDAV_COMMAND_TRUST):
            connection(reopened, target)
        assert not marker.exists()
