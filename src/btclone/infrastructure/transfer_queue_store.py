"""Transactional manual queue in the transfer database, independent of history pruning."""

from dataclasses import replace

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_queue import (
    MAX_ENTRIES,
    QueueEntry,
    QueueSnapshot,
    QueueState,
)
from btclone.domain.transfers import TransferProfile
from btclone.infrastructure.transfer_store import TransferStore, decode, encode


class TransferQueueStore:
    """Additive tables leave existing transfer profile and history payloads intact."""

    def __init__(self, store: TransferStore) -> None:
        self.store = store

    def load(self) -> QueueSnapshot:
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name IN ('manual_queue','queue_settings')"
            ).fetchone():
                db.execute(
                    "CREATE TABLE queue_settings (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, paused INTEGER NOT NULL, on_error INTEGER NOT NULL, resume INTEGER NOT NULL)"
                )
                db.execute("INSERT INTO queue_settings VALUES(1,0,0,0,0)")
                db.execute(
                    "CREATE TABLE manual_queue (id TEXT PRIMARY KEY, position INTEGER NOT NULL, profile TEXT NOT NULL, source_key TEXT NOT NULL, temporary INTEGER NOT NULL, state TEXT NOT NULL, issue TEXT NOT NULL)"
                )
            header = db.execute(
                "SELECT revision,paused,on_error,resume FROM queue_settings WHERE id=1"
            ).fetchone()
            rows = db.execute(
                "SELECT id,position,profile,source_key,temporary,state,issue FROM manual_queue ORDER BY position LIMIT ?",
                (MAX_ENTRIES + 1,),
            ).fetchall()
        if (
            not header
            or type(header[0]) is not int
            or header[0] < 0
            or len(rows) > MAX_ENTRIES
        ):
            raise OperationError(Issue.STATE_STORAGE)
        entries = []
        try:
            for index, (
                key,
                position,
                payload,
                location,
                temporary,
                state,
                issue,
            ) in enumerate(rows):
                profile = decode(payload)
                if position != index or not isinstance(profile, TransferProfile):
                    raise ValueError
                entries.append(
                    QueueEntry(
                        key,
                        profile,
                        location,
                        _flag(temporary),
                        QueueState(state),
                        Issue(issue),
                    )
                )
            count = sum(e.state == QueueState.RUNNING for e in entries)
            if (
                count > 8
                or len({e.profile.profile_id for e in entries[:count]}) != count
                or any(e.state != QueueState.RUNNING for e in entries[:count])
            ):
                raise ValueError
            return QueueSnapshot(
                tuple(entries),
                _flag(header[1]),
                _flag(header[2]),
                _flag(header[3]),
                header[0],
            )
        except (ValueError, TypeError, AttributeError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc

    def save(self, previous: QueueSnapshot, updated: QueueSnapshot) -> QueueSnapshot:
        """Commit intent before launch. Only write payloads for newly added IDs."""
        existing = {e.entry_id: (i, e) for i, e in enumerate(previous.manual)}
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                db.execute(
                    "UPDATE queue_settings SET revision=revision+1,paused=?,on_error=?,resume=? WHERE id=1 AND revision=?",
                    (
                        updated.paused and not updated.restored,
                        updated.pause_on_error,
                        updated.auto_resume,
                        previous.revision,
                    ),
                ).rowcount
                != 1
            ):
                raise OperationError(Issue.STATE_STORAGE)
            for i, entry in enumerate(updated.manual):
                old = existing.pop(entry.entry_id, None)
                if old is None:
                    db.execute(
                        "INSERT INTO manual_queue VALUES (?,?,?,?,?,?,?)",
                        (
                            entry.entry_id,
                            i,
                            encode(entry.profile, 131072),
                            entry.source_key,
                            entry.temporary,
                            entry.state,
                            entry.issue,
                        ),
                    )
                elif old != (i, entry) and (
                    db.execute(
                        "UPDATE manual_queue SET position=?,state=?,issue=? WHERE id=?",
                        (i, entry.state, entry.issue, entry.entry_id),
                    ).rowcount
                    != 1
                ):
                    raise OperationError(Issue.STATE_STORAGE)
            db.executemany(
                "DELETE FROM manual_queue WHERE id=?", ((key,) for key in existing)
            )
        return replace(updated, revision=previous.revision + 1)


def _flag(value: object) -> bool:
    if type(value) is not int or value not in (0, 1):
        raise ValueError("Invalid queue setting")
    return bool(value)
