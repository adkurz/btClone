"""Worker-owned scheduler reusing the real transfer preflight and history."""

from dataclasses import replace
from datetime import UTC, datetime

from btclone.application.schedule_queue import link_run, project_due
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import (
    Occurrence,
    OccurrenceState,
    Schedule,
    ScheduleState,
    Trigger,
)
from btclone.domain.transfers import TransferRun, TransferState
from btclone.infrastructure.logon import logon_identity
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.windows_clock import WindowsClock


class Scheduler:
    """Only the serialized application worker may call this service.

    Enabling a schedule authorizes the saved profile's overwrites, moves and
    deletions, including while mounts run, using the selected configuration.
    """

    def __init__(self, transfers: TransferService, *, login_key: str = "") -> None:
        self.transfers = transfers
        self.store = ScheduleStore(transfers.configurations.repository.directory)
        self.store.recover()
        self.claims: dict[str, Occurrence] = {}
        self.login_key = login_key
        self.suspended = False
        self.reconcile_profiles()
        transfers.schedule_store = self.store
        # A restarted scheduler rebuilds pending jobs from its own durable state.
        queue = transfers.queue
        queue.snapshot = replace(queue.snapshot, entries=queue.snapshot.manual)

    @property
    def current(self) -> Occurrence | None:
        """Most recent outstanding claim, including a launch awaiting its run ID."""
        return next(reversed(self.claims.values()), None)

    @current.setter
    def current(self, occurrence: Occurrence) -> None:
        self.claims[occurrence.schedule_id] = occurrence

    def reconcile_profiles(self) -> None:
        """Reconcile deleted and edited profiles without changing run history.

        Cross-database deletion may fail after the profile commit. Reconcile on
        startup, idle dispatch and Save so the orphan cannot run or occupy quota.
        An unreadable profile store raises instead of guessing an empty set.
        """
        profiles = {p.profile_id: p for p in self.transfers.profiles()}
        for schedule in self.store.schedules():
            profile = profiles.get(schedule.schedule_id)
            if profile is None:
                self.store.remove(schedule.schedule_id)
            elif schedule.state == ScheduleState.ENABLED:
                if schedule.profile != profile:
                    self.store.pause_changed_profile(profile)
                elif (
                    schedule.trigger == Trigger.SUCCESS
                    and schedule.after_profile not in profiles
                ):
                    self.pause(schedule, Issue.SCHEDULE_INPUT)

    def save(self, schedule: Schedule, now: datetime | None = None) -> None:
        self.transfers.idle()
        if schedule.state == ScheduleState.DISABLED:
            disabled_previous = next(
                (
                    s
                    for s in self.store.schedules()
                    if s.schedule_id == schedule.schedule_id
                ),
                schedule,
            )
            # Revoking automation must work even if its original source or
            # encrypted credential is currently unavailable. It grants no launch.
            self.store.save(
                replace(
                    disabled_previous,
                    state=ScheduleState.DISABLED,
                    next_at="",
                    event_run="",
                    issue=Issue.NONE,
                )
            )
            return
        binding = self.transfers.configurations.verified_active()
        if self.transfers.profile(schedule.schedule_id) != schedule.profile:
            raise OperationError(Issue.SCHEDULE_PROFILE_CHANGED)
        if not schedule.matches_binding(binding):
            raise OperationError(Issue.CONFIG_CONFLICT)
        self.reconcile_profiles()
        schedules = {s.schedule_id: s for s in self.store.schedules()}
        previous = schedules.get(schedule.schedule_id)
        schedules[schedule.schedule_id] = schedule
        # Reject event cycles, even through disabled entries, before persisting.
        visited: set[str] = set()
        cursor = schedule
        while cursor.trigger == Trigger.SUCCESS:
            if cursor.schedule_id in visited:
                raise OperationError(Issue.SCHEDULE_INPUT)
            visited.add(cursor.schedule_id)
            if not any(
                p.profile_id == cursor.after_profile for p in self.transfers.profiles()
            ):
                raise OperationError(Issue.SCHEDULE_INPUT)
            following = schedules.get(cursor.after_profile)
            if following is None:
                break
            cursor = following
        clock = WindowsClock() if schedule.trigger == Trigger.DAILY else None
        self.store.save(
            replace(
                schedule,
                issue=Issue.NONE,
                event_run="",
                next_at=schedule.following(now or datetime.now(UTC), clock),
                clock_key=clock.key if clock else "",
                deferred_login=self._deferred_login(schedule, previous, binding),
                approval_revision="",
            )
        )
        if self.current is None:
            self.suspended = False

    def _deferred_login(
        self, schedule: Schedule, previous: Schedule | None, binding: ConfigBinding
    ) -> str:
        """Exclude the activation session without consuming a real occurrence."""
        if schedule.trigger != Trigger.LOGIN:
            return ""
        if (
            previous is not None
            and previous.trigger == Trigger.LOGIN
            and previous.state == ScheduleState.ENABLED
            and previous.matches_binding(binding)
        ):
            # Saving an unchanged trigger must preserve a pending login run.
            return previous.deferred_login
        # A normal launch may save a schedule but cannot dispatch login work.
        # Record the same evidence even if --login is invoked later this session.
        return self.login_key or logon_identity(self.transfers.configurations.cancel)

    def pause(self, schedule: Schedule, issue: Issue) -> None:
        self.store.save(replace(schedule, state=ScheduleState.PAUSED, issue=issue))

    def _clock_snapshot(
        self, now: datetime, *, update: bool
    ) -> tuple[tuple[Schedule, ...], WindowsClock | None]:
        """Read Windows clock rules only at idle dispatch, before any claim."""
        schedules = self.store.schedules()
        if not update:
            return schedules, None
        clock = None
        for schedule in schedules:
            if (
                schedule.schedule_id in self.claims
                or schedule.state != ScheduleState.ENABLED
                or schedule.trigger != Trigger.DAILY
            ):
                continue
            try:
                clock = clock or WindowsClock()
                if schedule.clock_key != clock.key:
                    self.store.save(
                        replace(
                            schedule,
                            clock_key=clock.key,
                            next_at=schedule.following(now, clock),
                        )
                    )
            except OperationError as exc:
                self.pause(schedule, exc.issue)
                raise
        return schedules, clock

    def tick(
        self,
        now: datetime | None = None,
        event: TransferRun | None = None,
        *,
        dispatch: bool = True,
        reset_cancel: bool = True,
        include_manual: bool = False,
    ) -> TransferRun | None:
        """Project due jobs even while paused. Claim only the first eligible job."""
        self._coalesce_event(event)
        if self.suspended:
            return None
        now = (now or datetime.now(UTC)).astimezone(UTC)
        queue = self.transfers.queue
        busy = len(self.claims) >= queue.limits.slots or not queue.has_slot()
        if not busy and dispatch:
            self.reconcile_profiles()
        schedules, clock = self._clock_snapshot(now, update=not busy and dispatch)
        due = project_due(
            queue,
            schedules,
            now,
            self.login_key,
            self.store.claimed_logins(self.login_key),
            clock.key if clock else None,
        )
        if busy or not dispatch:
            return None
        while (
            entry := queue.candidate()
            if queue.limits.slots > 1
            else queue.snapshot.next_entry
        ):
            if not entry.trigger:
                return queue.launch(entry) if include_manual else None
            schedule, key = due[entry.profile.profile_id]
            occurrence = Occurrence(
                schedule.schedule_id,
                key,
                now.isoformat(),
                OccurrenceState.RUNNING,
            )
            try:
                next_at = schedule.following(now, clock)
            except OperationError as exc:
                self.pause(schedule, exc.issue)
                raise
            after = replace(
                schedule,
                next_at=next_at,
                last_event=schedule.event_run or schedule.last_event,
                event_run="",
            )
            if not self.store.claim(
                schedule, after, occurrence, capacity=queue.limits.slots
            ):
                queue.snapshot = queue.snapshot.update(entry, None)
                continue
            self.current = occurrence
            schedule = after
            try:
                schedule = self.validate(schedule)
                if queue.limits.slots > 1:
                    run = self.transfers.start(
                        schedule.profile,
                        reset_cancel=reset_cancel,
                        scheduled=True,
                        predecessors=queue.predecessors(entry),
                    )
                else:
                    run = self.transfers.start(
                        schedule.profile, reset_cancel=reset_cancel
                    )
            except Exception as exc:
                run_id = self.transfers.failed_start_run_id()
                if run_id is None:
                    self.fail(exc, occurrence)
                    queue.snapshot = queue.snapshot.update(entry, None)
                    if queue.preferences.pause_on_error:
                        queue.change("pause", enabled=True)
                    raise
                # The launch failed after acquiring a child. Keep the claim
                # until poll observes the end of that exact run.
                if isinstance(exc, OperationError) and exc.issue == Issue.STATE_STORAGE:
                    self.suspended = True
                link_run(queue, entry, run_id)
                self._record_run_link(occurrence, run_id)
                raise
            link_run(queue, entry, run.run_id)
            self._record_run_link(occurrence, run.run_id)
            return run
        return None

    def _record_run_link(self, occurrence: Occurrence, run_id: str) -> None:
        self.current = replace(occurrence, run_id=run_id)
        try:
            self.store.record(self.claims[occurrence.schedule_id])
        except Exception:
            self.suspended = True
            raise

    def _coalesce_event(self, event: TransferRun | None) -> None:
        """Persist success fan-out even when dispatch is deferred by other work."""
        if (
            event is None
            or event.preview
            or event.temporary
            or event.state != TransferState.SUCCEEDED
        ):
            return
        dependents = [
            schedule
            for schedule in self.store.schedules()
            if schedule.state == ScheduleState.ENABLED
            and schedule.trigger == Trigger.SUCCESS
            and schedule.after_profile == event.profile.profile_id
            and event.run_id not in {schedule.last_event, schedule.event_run}
        ]
        # A queued snapshot can still write to an old destination after an edit.
        # Reject it before it can replace a valid pending success.
        if not dependents or not any(
            event.profile.same_transfer_as(p) for p in self.transfers.profiles()
        ):
            return
        for schedule in dependents:
            if schedule.schedule_id in self.claims:
                self.store.pending_event(schedule, event.run_id)
            else:
                self.store.save(replace(schedule, event_run=event.run_id))

    def validate(self, schedule: Schedule) -> Schedule:
        """Check the saved profile and resolve the current bound configuration."""
        if self.transfers.profile(schedule.schedule_id) != schedule.profile:
            raise OperationError(Issue.SCHEDULE_PROFILE_CHANGED)
        configs = self.transfers.configurations
        binding = configs.verified_active()
        if not schedule.matches_binding(binding):
            raise OperationError(Issue.CONFIG_CONFLICT)
        return schedule

    def advance(
        self, run: TransferRun | None, *, allow_launch: bool = True
    ) -> TransferRun | None:
        """Persist each observed transition; return a real automatic child if any."""
        if not run:
            return run
        occurrence = next(
            (o for o in self.claims.values() if o.run_id == run.run_id), None
        )
        if occurrence is None:
            return run
        if run.state.active:
            return run
        schedule = next(
            (
                s
                for s in self.store.schedules()
                if s.schedule_id == occurrence.schedule_id
            ),
            None,
        )
        if schedule is None:
            raise OperationError(Issue.STATE_STORAGE)
        pause_issue = Issue.STATE_STORAGE if self.suspended else None
        try:
            if run.state == TransferState.REVIEW:
                terminal = replace(
                    occurrence,
                    state=OccurrenceState.REVIEW,
                    issue=Issue.TRANSFER_REVIEW,
                )
            else:
                succeeded = run.state == TransferState.SUCCEEDED
                terminal = replace(
                    occurrence,
                    state=OccurrenceState.SUCCEEDED
                    if succeeded
                    else OccurrenceState.FAILED,
                    issue=run.issue,
                )
            self.store.record(terminal, pause_issue=pause_issue)
            if terminal.state != OccurrenceState.SUCCEEDED or pause_issue is not None:
                self.transfers.review = None
        except Exception:
            # Never mislabel success or release a claim before the transaction.
            self.suspended = True
            raise
        del self.claims[occurrence.schedule_id]
        self.transfers.queue.finish(run)
        return run

    def fail(self, error: Exception, occurrence: Occurrence) -> None:
        """Keep ownership on uncertain child outcomes; stop all further dispatch."""
        issue = error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
        self.transfers.review = None
        if not self.transfers.active() or (
            self.transfers.queue.limits.slots > 1 and not occurrence.run_id
        ):
            failed = replace(occurrence, state=OccurrenceState.FAILED, issue=issue)
            try:
                self.store.record(failed)
            except Exception:
                self.suspended = True
                raise
            del self.claims[occurrence.schedule_id]
            self.transfers.queue.record_launch_failure(issue, self.transfers.completed)
        else:
            self.suspended = True
