"""Commit a new transfer profile and its optional disabled schedule together."""

from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Schedule
from btclone.domain.transfers import TransferProfile
from btclone.infrastructure import schedule_store, transfer_store
from btclone.infrastructure.paths import verify_leaf


def save_duplicate(
    transfers: transfer_store.TransferStore,
    schedules: schedule_store.ScheduleStore,
    binding: ConfigBinding,
    original: TransferProfile,
    draft: TransferProfile,
) -> None:
    """Use one SQLite transaction across the two local rollback-journal stores.

    Only copy the trigger settings. In particular, even an enabled source
    grants no authority to run the new profile or replay a pending event.
    """
    value = transfer_store.encode(draft, 131072)
    with schedules.connect() as db:
        verify_leaf(transfers.path)
        db.execute("ATTACH DATABASE ? AS jobs", (transfers.path.as_uri() + "?mode=rw",))
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT value FROM jobs.profiles WHERE id=?", (original.profile_id,)
        ).fetchone()
        if row is None or transfer_store.decode(row[0]) != original:
            raise OperationError(Issue.TRANSFER_INPUT)
        # A previous interrupted deletion can leave an orphaned schedule.
        # Never let a new profile inherit authority from an existing UUID.
        if db.execute(
            "SELECT 1 FROM main.schedules WHERE id=?", (draft.profile_id,)
        ).fetchone():
            raise OperationError(Issue.STATE_STORAGE)
        if db.execute("SELECT COUNT(*) FROM jobs.profiles").fetchone()[0] >= 128:
            raise OperationError(Issue.TRANSFER_BUSY)
        db.execute("INSERT INTO jobs.profiles VALUES (?,?)", (draft.profile_id, value))
        row = db.execute(
            "SELECT value FROM main.schedules WHERE id=?", (original.profile_id,)
        ).fetchone()
        if row is None:
            return
        source = schedule_store.schedule_from(row[0])
        if source.schedule_id != original.profile_id:
            raise OperationError(Issue.STATE_STORAGE)
        if db.execute("SELECT COUNT(*) FROM main.schedules").fetchone()[0] >= 128:
            raise OperationError(Issue.TRANSFER_BUSY)
        schedule = Schedule(
            draft,
            binding.source,
            binding.path,
            binding.cwd,
            binding.location_context,
            trigger=source.trigger,
            interval_s=source.interval_s,
            local_time=source.local_time,
            after_profile=source.after_profile,
        )
        db.execute(
            "INSERT INTO main.schedules VALUES (?,?)",
            (draft.profile_id, schedule_store.encode(schedule)),
        )
