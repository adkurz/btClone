"""Existing configuration journals leave saved profile identities intact."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.mounts import MountProfile
from btclone.domain.scheduling import Schedule
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_repository import ConfigRepository, encode
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.transfer_store import TransferStore


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_old_journal_is_ignored_and_existing_profiles_are_preserved(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remote = remotes.list()[0]
    binding = service.repository.active()
    directory = service.repository.directory
    mount = MountProfile(str(uuid4()), binding.config_id, remote.remote_id, "Existing")
    transfer = TransferProfile.new(
        binding.config_id,
        "Existing transfer",
        Endpoint("", remote.remote_id),
        Endpoint(str(root / "output")),
    )
    schedule = Schedule(
        transfer, binding.source, binding.path, binding.cwd, binding.location_context
    )
    MountStore(directory).save(mount)
    TransferStore(directory).save(transfer)
    ScheduleStore(directory).save(schedule)
    journal_id = str(uuid4())
    work = directory / "config-transactions"
    prepare_private_directory(work)
    candidate = work / journal_id / "candidate.conf"
    prepare_private_directory(candidate.parent)
    write_private(candidate, b"old candidate bytes")
    journal = json.dumps(
        {
            "operation_id": journal_id,
            "before": json.loads(encode(binding)),
            "after": json.loads(encode(binding)),
            "candidate": str(candidate),
            "phase": "commit_intent",
            "action": "replace",
        }
    )
    with service.repository.connect() as db:
        assert (
            db.execute(
                "SELECT name FROM sqlite_schema WHERE name IN ('pending', 'history')"
            ).fetchall()
            == []
        )
        db.execute("CREATE TABLE pending (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("CREATE TABLE history (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("INSERT INTO pending VALUES (1, ?)", (journal,))
        db.execute("INSERT INTO history VALUES (?, ?)", (journal_id, "legacy history"))
        version = db.execute("PRAGMA user_version").fetchone()
    path = Path(binding.path)
    previous = path.read_bytes()
    service.repository = ConfigRepository(directory)

    view = service.reload()
    assert view.state == ConfigState.READY
    assert view.binding == binding
    assert view.remote_rows == (remote,)
    assert MountStore(directory).profiles() == (mount,)
    assert TransferStore(directory).profiles() == (transfer,)
    assert ScheduleStore(directory).schedules() == (schedule,)
    assert service.definitions(view.binding)[remote.name]
    assert path.read_bytes() == previous
    assert candidate.read_bytes() == b"old candidate bytes"
    with service.repository.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == version
        assert db.execute("SELECT value FROM pending").fetchone() == (journal,)
        assert db.execute("SELECT value FROM history").fetchone() == ("legacy history",)
