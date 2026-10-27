"""A single recoverable executable-selection transaction, separate from configs."""

import json
import re
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_directory, verify_leaf


@dataclass(frozen=True)
class MaintenanceRecord:
    before: Assessment
    after: Assessment | None = None
    stage: str = "prepared"

    def __post_init__(self) -> None:
        if self.stage not in {"prepared", "installed", "switched", "rolled_back"} or (
            self.stage in {"installed", "switched"} and self.after is None
        ):
            raise ValueError("Invalid maintenance transition")
        for assessment in (self.before,) + (
            (self.after,) if self.after is not None else ()
        ):
            if (
                type(assessment) is not Assessment
                or assessment.state != State.READY
                or not Path(assessment.path).is_absolute()
                or re.fullmatch(
                    r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", assessment.version
                )
                is None
                or len(assessment.sha256) != 64
                or any(c not in "0123456789abcdef" for c in assessment.sha256)
            ):
                raise ValueError("Invalid owned executable observation")


class MaintenanceStore:
    """Retain exact validated executable hashes, never config contents or secrets."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "maintenance.sqlite3"
        verify_leaf(self.path)
        if not self.path.exists():
            write_private(self.path, b"")
        with self.connect() as db:
            app = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            tables = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if (app, version, tables) == (0, 0, []):
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TABLE maintenance (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)"
                )
                db.execute("PRAGMA application_id=1112818509")
                db.execute("PRAGMA user_version=1")
            elif (app, version) != (1112818509, 1):
                raise OperationError(Issue.STATE_STORAGE)
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        db = None
        try:
            verify_leaf(self.path)
            if self.path.stat().st_size > 1024 * 1024:
                raise OperationError(Issue.STATE_STORAGE)
            db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=2)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
        except (sqlite3.Error, OSError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if db is not None:
                db.close()

    def load(self) -> MaintenanceRecord | None:
        with self.connect() as db:
            row = db.execute("SELECT value FROM maintenance WHERE id=1").fetchone()
        if row is None:
            return None
        try:
            if len(row[0]) > 65536:
                raise ValueError("Oversized maintenance record")
            raw = json.loads(row[0])
            for key in ("before", "after"):
                if raw[key] is not None:
                    data = raw[key]
                    data["state"] = State(data["state"])
                    data["issue"] = Issue(data["issue"])
                    raw[key] = Assessment(**data)
                    if (
                        raw[key].state != State.READY
                        or not Path(raw[key].path).is_absolute()
                        or len(raw[key].sha256) != 64
                        or any(c not in "0123456789abcdef" for c in raw[key].sha256)
                    ):
                        raise ValueError("Invalid executable record")
            if raw["stage"] not in {"prepared", "installed", "switched", "rolled_back"}:
                raise ValueError("Invalid maintenance stage")
            return MaintenanceRecord(**raw)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc

    def save(self, value: MaintenanceRecord) -> None:
        payload = json.dumps(asdict(value))
        if len(payload.encode("utf-8")) > 65536:
            raise OperationError(Issue.STATE_STORAGE)
        with self.connect() as db:
            db.execute(
                "INSERT INTO maintenance VALUES(1,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
                (payload,),
            )
