"""Batch only historical setup rows; assertions still exercise TransferStore."""

from collections.abc import Iterable

from btclone.domain.transfers import TransferRun
from btclone.infrastructure.transfer_store import TransferStore, encode


def seed_history(store: TransferStore, runs: Iterable[TransferRun]) -> None:
    """Prepare filler in one real transaction, without simulating retention.

    Callers keep real record() calls across the 200-row boundary and after the
    setup. This helper deliberately does not prune, recover, or change profiles.
    """
    with store.connect() as db:
        db.executemany(
            "INSERT INTO history VALUES (?,?)",
            ((run.run_id, encode(run, 262144)) for run in runs),
        )
