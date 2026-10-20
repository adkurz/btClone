"""Private SQLite retry intent, independent from retained cache/run evidence."""

from btclone.domain.models import Issue, OperationError
from btclone.domain.mount_recovery import RecoveryPolicy
from btclone.infrastructure.mount_store import MountStore


class RecoveryStore:
    def __init__(self, store: MountStore) -> None:
        self.store = store
        with store.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS recovery (id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE, desired INTEGER NOT NULL, automatic INTEGER NOT NULL, attempts INTEGER NOT NULL, due REAL NOT NULL, issue TEXT NOT NULL)"
            )

    def read(self, identity: str) -> RecoveryPolicy:
        with self.store.connect() as db:
            row = db.execute(
                "SELECT desired,automatic,attempts,due,issue FROM recovery WHERE id=?",
                (identity,),
            ).fetchone()
        if row is None:
            return RecoveryPolicy()
        try:
            if row[0] not in (0, 1) or row[1] not in (0, 1):
                raise ValueError
            return RecoveryPolicy(
                bool(row[0]), bool(row[1]), row[2], row[3], Issue(row[4])
            )
        except (ValueError, TypeError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc

    def write(self, identity: str, policy: RecoveryPolicy) -> None:
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO recovery VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET desired=excluded.desired,automatic=excluded.automatic,attempts=excluded.attempts,due=excluded.due,issue=excluded.issue",
                (
                    identity,
                    policy.desired,
                    policy.automatic,
                    policy.attempts,
                    policy.due,
                    policy.issue.value,
                ),
            )
