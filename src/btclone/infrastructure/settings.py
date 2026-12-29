"""Transactional nonsecret preferences; corruption is never silently reset."""

import json
import sqlite3
from dataclasses import asdict, replace
from pathlib import Path
from typing import cast

from btclone.domain.hotkeys import Hotkey
from btclone.domain.models import (
    Appearance,
    Assessment,
    Issue,
    NotificationMode,
    OperationError,
    QueueSettingsUpdate,
    Settings,
    SizeUnit,
    State,
    TransferLimits,
    language_preference,
)
from btclone.infrastructure.paths import prepare_directory, verify_leaf
from btclone.infrastructure.settings_migration import (
    SCHEMA_VERSION,
    add_transfer_limits,
    migrate,
)

APPLICATION_ID = 0x52434D31


class SqliteSettings:
    """Each call owns its connection; worker threads never share SQLite handles."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "settings.sqlite3"
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        verify_leaf(self.path)
        if self.path.exists() and self.path.stat().st_size > 8 * 1024 * 1024:
            raise OperationError(Issue.STATE_STORAGE)
        connection = sqlite3.connect(self.path, timeout=2.0)
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA synchronous=FULL")
        except sqlite3.Error:
            connection.close()
            raise
        return connection

    def _initialize(self) -> None:
        connection: sqlite3.Connection | None = None
        try:
            with self._connect() as connection:
                app_id = connection.execute("PRAGMA application_id").fetchone()[0]
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                tables = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
                if app_id == 0 and version == 0 and not tables:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        "CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), "
                        "language TEXT NOT NULL, selected TEXT, revision INTEGER NOT NULL, "
                        "close_to_tray INTEGER NOT NULL DEFAULT 0 CHECK(close_to_tray IN (0,1)), "
                        "toggle_window_hotkey TEXT NOT NULL DEFAULT 'CTRL+SHIFT+ALT+C', "
                        "size_unit TEXT NOT NULL DEFAULT 'automatic' "
                        "CHECK(size_unit IN ('automatic','bytes','kb','mb','gb')), "
                        "notifications TEXT NOT NULL DEFAULT 'errors' CHECK(notifications IN ('errors','all','quiet')), "
                        "appearance TEXT NOT NULL DEFAULT 'system' CHECK(appearance IN ('system','light','dark')), "
                        "default_mount_parent TEXT NOT NULL DEFAULT '')"
                    )
                    connection.execute(
                        "INSERT INTO settings (id, language, selected, revision) VALUES(1, 'system', NULL, 0)"
                    )
                    add_transfer_limits(connection)
                    connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                elif app_id != APPLICATION_ID or not 1 <= version <= SCHEMA_VERSION:
                    raise OperationError(Issue.STATE_STORAGE)
                if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise OperationError(Issue.STATE_STORAGE)
                if app_id == APPLICATION_ID and version < SCHEMA_VERSION:
                    migrate(connection, self.path)
        except (sqlite3.Error, OperationError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def load(self) -> Settings:
        connection: sqlite3.Connection | None = None
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT language, selected, revision, close_to_tray, toggle_window_hotkey, "
                    "size_unit, notifications, appearance, default_mount_parent, transfer_jobs, transfer_bandwidth FROM settings WHERE id=1"
                ).fetchone()
                if row is None:
                    raise OperationError(Issue.STATE_STORAGE)
                selected = None
                if row[1] is not None:
                    if len(row[1]) > 65536:
                        raise OperationError(Issue.STATE_STORAGE)
                    data = cast(dict[str, str], json.loads(row[1]))
                    selected = Assessment(
                        state=State(data.pop("state")),
                        issue=Issue(data.pop("issue")),
                        **data,
                    )
                    if not Path(selected.path).is_absolute():
                        raise OperationError(Issue.STATE_STORAGE)
                if (
                    type(row[3]) is not int
                    or row[3] not in {0, 1}
                    or not isinstance(row[8], str)
                ):
                    raise OperationError(Issue.STATE_STORAGE)
                return Settings(
                    language_preference(row[0]),
                    selected,
                    int(row[2]),
                    bool(row[3]),
                    str(Hotkey.parse(row[4])),
                    SizeUnit(row[5]),
                    NotificationMode(row[6]),
                    Appearance(row[7]),
                    row[8],
                    TransferLimits(row[9], row[10]),
                )
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def save(
        self, settings: Settings, *, queue: QueueSettingsUpdate | None = None
    ) -> Settings:
        connection: sqlite3.Connection | None = None
        try:
            hotkey = str(Hotkey.parse(settings.toggle_window_hotkey))
            if (
                type(settings.close_to_tray) is not bool
                or type(settings.size_unit) is not SizeUnit
                or type(settings.notifications) is not NotificationMode
                or type(settings.appearance) is not Appearance
                or not isinstance(settings.default_mount_parent, str)
                or not isinstance(settings.transfer_limits, TransferLimits)
            ):
                raise OperationError(Issue.STATE_STORAGE)
            selected = (
                json.dumps(asdict(settings.selected)) if settings.selected else None
            )
            with self._connect() as connection:
                if queue is not None:
                    self._update_queue(connection, queue)
                cursor = connection.execute(
                    "UPDATE settings SET language=?, selected=?, close_to_tray=?, toggle_window_hotkey=?, "
                    "size_unit=?, notifications=?, appearance=?, default_mount_parent=?, transfer_jobs=?, transfer_bandwidth=?, revision=revision+1 "
                    "WHERE id=1 AND revision=?",
                    (
                        language_preference(settings.language),
                        selected,
                        settings.close_to_tray,
                        hotkey,
                        settings.size_unit.value,
                        settings.notifications.value,
                        settings.appearance.value,
                        settings.default_mount_parent,
                        settings.transfer_limits.jobs,
                        settings.transfer_limits.bandwidth,
                        settings.revision,
                    ),
                )
                if cursor.rowcount != 1:
                    raise OperationError(Issue.STATE_STORAGE)
            return replace(
                settings, revision=settings.revision + 1, toggle_window_hotkey=hotkey
            )
        except (sqlite3.Error, ValueError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def _update_queue(
        self, connection: sqlite3.Connection, update: QueueSettingsUpdate
    ) -> None:
        """Use one transaction for both revisions without rewriting jobs or pause state."""
        path = self.path.with_name("transfers.sqlite3")
        verify_leaf(path)
        if (
            not path.is_file()
            or type(update.pause_on_error) is not bool
            or type(update.auto_resume) is not bool
        ):
            raise OperationError(Issue.STATE_STORAGE)
        connection.execute("ATTACH DATABASE ? AS transfers", (str(path),))
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(
            "UPDATE transfers.queue_settings SET on_error=?, resume=?, revision=revision+1 "
            "WHERE id=1 AND revision=?",
            (update.pause_on_error, update.auto_resume, update.revision),
        )
        if cursor.rowcount != 1:
            raise OperationError(Issue.STATE_STORAGE)
