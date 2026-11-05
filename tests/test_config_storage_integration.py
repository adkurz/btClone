"""Capacity exhaustion preserves real same-mode files and explicit reconciliation."""

import sqlite3
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_repository
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_repository import ConfigRepository, encode


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_capacity_blocks_publication_and_keeps_real_source_reconcilable(
    configs, monkeypatch, mode, source
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    transactions = ConfigTransactions(service)
    binding = service.verified_active()
    live = Path(binding.path)
    original = live.read_bytes()
    rows = remotes.list()
    pending, definitions = transactions.commit.prepare(
        binding, live, mode, None, "replace"
    )
    candidate = replace(
        pending.after,
        path=pending.candidate,
        observation=observe(Path(pending.candidate)),
    )
    with service.repository.connect() as connection:
        retained = dict(connection.execute("SELECT id,value FROM history"))
    # Leave bounded B-tree/index headroom for the small retained intent. The
    # prospective 4,096-remote payload still cannot fit. Archival can reuse
    # payload pages, but is not a promise of zero SQLite index-page growth.
    limit = service.repository.path.stat().st_size + 65536
    # Publish must durably store its complete prospective identity set before
    # the live-file commit. Force real SQLITE_FULL at that exact boundary.
    identities = tuple((str(uuid4()), str(i) + "x" * 115, "local") for i in range(4096))
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", limit)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE) as failure:
        remotes.publish(pending, candidate, definitions, identities)
    assert isinstance(failure.value.__cause__, sqlite3.Error)
    assert failure.value.__cause__.sqlite_errorcode == sqlite3.SQLITE_FULL
    reopened = ConfigRepository(service.repository.directory)
    assert reopened.active() == binding and reopened.pending() == pending
    assert live.read_bytes() == original and observe(live) == binding.observation
    assert Path(pending.candidate).is_file()
    assert service.reload().state == ConfigState.RECOVERY
    if binding.credential:
        assert reopened.reference_in_use(binding.credential)
        assert (
            service.secrets.retrieve(binding.credential) == "Disposable-config-unlock!"
        )
    # Explicit reconciliation archives the original validated intent within
    # the same quota. It never repeats or rolls back a live write.
    view = transactions.reconcile()
    assert view.state == ConfigState.READY and view.binding == binding
    assert view.remote_rows == rows
    assert reopened.pending() is None
    with reopened.connect() as connection:
        assert dict(connection.execute("SELECT id,value FROM history")) == {
            **retained,
            pending.operation_id: encode(pending),
        }
    assert live.read_bytes() == original
    assert service.repository.path.stat().st_size <= limit
