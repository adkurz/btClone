"""Latest profile results survive paging and v1 upgrades in every config mode."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from history_helpers import seed_history
from test_crypt_remotes_integration import ready
from test_transfers_integration import run, wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_results_remain_available_after_paging_upgrade_and_restart(
    configs, monkeypatch, mode, source
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    service = TransferService(config)
    src, dst = root / "input", root / "output"
    src.mkdir()
    payload = b"real retained transfer result"
    (src / "payload.txt").write_bytes(payload)
    completed_profile = TransferProfile.new(
        binding.config_id, "Completed", Endpoint(str(src)), Endpoint(str(dst))
    )
    completed = run(service, completed_profile)
    failed_profile = replace(completed_profile, profile_id=str(uuid4()), name="Failed")
    service.save(failed_profile)
    # A real dry-run reports rclone's failure to open the missing source.
    (src / "payload.txt").unlink()
    src.rmdir()
    service.preview(failed_profile.profile_id)
    failed = wait(service)
    assert (
        failed.state == TransferState.FAILED and failed.issue == Issue.TRANSFER_FAILED
    )
    assert failed.preview and failed.exit_code not in {0, None}
    assert service.latest()[0] == failed
    src.mkdir()
    (src / "payload.txt").write_bytes(payload)
    newer = replace(completed_profile, profile_id=str(uuid4()), name="Frequent runs")
    service.save(newer)
    # Fixture history, not 201 simulated production transfers.
    seed_history(
        service.store,
        (replace(completed, run_id=str(uuid4()), profile=newer) for _ in range(198)),
    )
    for _ in range(3):
        service.store.record(replace(completed, run_id=str(uuid4()), profile=newer))
    page = service.history()
    assert len(page) == 200 and completed not in page and failed not in page
    assert service.history(page[-1].run_id) == (failed, completed)
    with service.store.connect() as db:
        db.execute("DROP INDEX history_profile")
        db.execute("PRAGMA user_version=1")
        before = db.execute("SELECT id,value FROM history ORDER BY rowid").fetchall()
    restarted = TransferService(config)
    assert restarted.latest() == (page[0], failed, completed)
    with restarted.store.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert (
            db.execute("SELECT id,value FROM history ORDER BY rowid").fetchall()
            == before
        )
    assert (
        len(tuple(config.repository.directory.glob("transfers-v1-*.sqlite3.backup")))
        == 1
    )
    assert (dst / "payload.txt").read_bytes() == payload
    assert (src / "payload.txt").read_bytes() == payload
    assert config.repository.active() == binding
    assert Path(binding.path).read_bytes() == original
    assert not restarted.active() and restarted.review is None
