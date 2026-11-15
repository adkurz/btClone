"""Real deferred setup, final save guards and pre-publication recovery."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "phase", ["prepared", "validated", "commit_intent", "written", "external"]
)
def test_startup_retires_only_unchanged_legacy_pre_intent_edits(
    configs, monkeypatch, mode, phase
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    rows = remotes.list()
    binding = service.repository.active()
    path = Path(binding.path)
    before = path.read_bytes()
    pending, _ = remotes.transactions.commit.prepare(
        binding, path, mode, None, "replace"
    )
    if phase == "external":
        before += b"\n# external writer during legacy edit\n"
        path.write_bytes(before)
    else:
        pending = replace(pending, phase=phase)
        service.repository.update(pending)

    view = service.reload(startup=True)
    if phase in {"prepared", "validated"}:
        assert view.state == ConfigState.READY and view.remote_rows == rows
        assert service.repository.pending() is None
        with service.repository.connect() as db:
            assert db.execute(
                "SELECT id FROM history WHERE id=?", (pending.operation_id,)
            ).fetchone()
    else:
        assert view.state == ConfigState.RECOVERY and view.remote_rows is None
        assert service.repository.pending() == pending
    assert path.read_bytes() == before
    assert Path(pending.candidate).is_file()
