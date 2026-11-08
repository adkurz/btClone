"""Retired additions-only metadata remains readable without controlling execution."""

import json
from dataclasses import asdict, replace

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_transfers import run

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferMetrics, TransferState
from btclone.infrastructure.transfer_arguments import arguments
from btclone.infrastructure.transfer_store import TransferStore, decode
from btclone.ui.transfer_text import detail_text


@pytest.mark.parametrize("legacy", [True, False, "missing"])
@pytest.mark.parametrize("state", [TransferState.SUCCEEDED, TransferState.RUNNING])
def test_old_run_metadata_survives_reopen_and_interruption_recovery(
    workspace, legacy, state
):
    original = run(
        preview=False,
        state=state,
        additions_only=legacy is True,
        metrics=TransferMetrics(bytes=42, transfers=1),
        source="source:files",
        destination="destination:files",
    )
    raw = asdict(original)
    if legacy == "missing":
        raw.pop("additions_only")
    payload = json.dumps(raw)
    store = TransferStore(workspace)
    store.save(original.profile)
    with store.connect() as db:
        db.execute("INSERT INTO history VALUES (?,?)", (original.run_id, payload))

    reopened = TransferStore(workspace)
    assert reopened.history() == (original,)
    assert reopened.latest() == (original,)
    with reopened.connect() as db:
        assert db.execute("SELECT value FROM history").fetchone()[0] == payload

    reopened.recover()
    recovered = reopened.history()[0]
    if state == TransferState.RUNNING:
        assert recovered.state == TransferState.INTERRUPTED
        assert recovered.issue == Issue.OUTCOME_UNKNOWN and recovered.finished_at
        assert (
            replace(recovered, state=state, issue=Issue.NONE, finished_at="")
            == original
        )
    else:
        assert recovered == original


@pytest.mark.parametrize("language", LANGUAGES)
def test_legacy_history_keeps_its_localized_mode_explanation(language):
    historical = run(preview=False, state=TransferState.SUCCEEDED, additions_only=True)
    restored = decode(json.dumps(asdict(historical)), run=True)
    translation = CatalogTranslation(language)
    ordinary = replace(historical, additions_only=False)
    # This persisted distinction must still be visible in historical run details.
    assert detail_text(restored, translation.gettext, language) != detail_text(
        ordinary, translation.gettext, language
    )


@pytest.mark.parametrize("legacy", [False, True])
def test_historical_mode_cannot_change_transfer_arguments(legacy):
    historical = run(preview=False, additions_only=legacy)
    args = arguments(historical, "source", "destination", "backup")
    assert "--ignore-existing" not in args
    assert args == arguments(
        replace(historical, additions_only=False), "source", "destination", "backup"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"additions_only": 1},
        {"additions_only": "true"},
        {"additions_only": None},
        {"preview": True},
        {"kind": "move"},
        {"kind": "sync"},
        {"kind": "bisync"},
    ],
)
def test_invalid_legacy_run_metadata_still_fails_closed(changes):
    raw = asdict(run(preview=False, additions_only=True))
    if "kind" in changes:
        raw["profile"]["kind"] = changes["kind"]
    else:
        raw.update(changes)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        decode(json.dumps(raw), run=True)
