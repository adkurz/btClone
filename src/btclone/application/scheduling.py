"""Worker-owned scheduler reusing the real transfer preflight and history."""

from dataclasses import replace
from datetime import UTC, datetime

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import (
    Occurrence,
    OccurrenceState,
    Schedule,
    ScheduleState,
    Trigger,
    utc,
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
        self.current: Occurrence | None = None
        self.login_key = login_key
        self.suspended = False
        self.reconcile_profiles()
        transfers.schedule_store = self.store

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
        if not self.matches(
            schedule,
            binding.config_id,
            binding.path,
            binding.cwd,
            binding.source,
            binding.location_context,
        ):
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
                deferred_login=self._deferred_login(schedule, previous),
                approval_revision="",
            )
        )
        if self.current is None:
            self.suspended = False

    def _deferred_login(self, schedule: Schedule, previous: Schedule | None) -> str:
        """Exclude the activation session without consuming a real occurrence."""
        if schedule.trigger != Trigger.LOGIN:
            return ""
        if (
            previous is not None
            and previous.trigger == Trigger.LOGIN
            and previous.state == ScheduleState.ENABLED
        ):
            # Saving an unchanged trigger must preserve a pending login run.
            return previous.deferred_login
        # A normal launch may save a schedule but cannot dispatch login work.
        # Record the same evidence even if --login is invoked later this session.
        return self.login_key or logon_identity(self.transfers.configurations.cancel)

    @staticmethod
    def matches(
        schedule: Schedule,
        config: str,
        path: str,
        cwd: str,
        source: object,
        location: tuple[tuple[str, str], ...],
    ) -> bool:
        return (
            schedule.profile.config_id,
            schedule.path,
            schedule.cwd,
            schedule.source,
            schedule.location_context,
        ) == (config, path, cwd, source, location)

    def pause(self, schedule: Schedule, issue: Issue) -> None:
        self.store.save(replace(schedule, state=ScheduleState.PAUSED, issue=issue))

    def tick(
        self,
        now: datetime | None = None,
        event: TransferRun | None = None,
        *,
        dispatch: bool = True,
        reset_cancel: bool = True,
    ) -> TransferRun | None:
        """Coalesce overdue time triggers; busy supervisors defer without a queue.

        Event triggers consume only newly observed successful real runs, never
        replay old history after restart. Login keys identify the Windows logon,
        so restarting the application cannot repeat login work in that logon.
        The desktop passes reset_cancel=False after initializing cancellation
        under its dispatch gate.
        """
        self._coalesce_event(event)
        if not dispatch or self.suspended or self.current or self.transfers.active():
            return None
        now = (now or datetime.now(UTC)).astimezone(UTC)
        self.reconcile_profiles()
        clock = None
        for schedule in sorted(
            self.store.schedules(),
            key=lambda s: (
                utc(s.next_at) if s.next_at else datetime.min.replace(tzinfo=UTC),
                s.schedule_id,
            ),
        ):
            if schedule.state != ScheduleState.ENABLED:
                continue
            if schedule.trigger == Trigger.DAILY:
                try:
                    clock = clock or WindowsClock()
                    if schedule.clock_key != clock.key:
                        # Never dispatch a deadline belonging to former Windows
                        # rules (or a legacy selected zone), even after restart.
                        self.store.save(
                            replace(
                                schedule,
                                clock_key=clock.key,
                                next_at=schedule.following(now, clock),
                            )
                        )
                        continue
                except OperationError as exc:
                    self.pause(schedule, exc.issue)
                    raise
            key = self._occurrence_key(schedule, now)
            if not key:
                continue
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
            if not self.store.claim(schedule, after, occurrence):
                continue
            self.current = occurrence
            schedule = after
            try:
                schedule = self.validate(schedule)
                run = self.transfers.start(schedule.profile, reset_cancel=reset_cancel)
            except Exception as exc:
                run_id = self.transfers.failed_start_run_id()
                if run_id is None:
                    self.fail(exc)
                    raise
                # The launch failed after acquiring a child. Keep the claim
                # until poll observes the end of that exact run.
                if isinstance(exc, OperationError) and exc.issue == Issue.STATE_STORAGE:
                    self.suspended = True
                self._record_run_link(occurrence, run_id)
                raise
            self._record_run_link(occurrence, run.run_id)
            return run
        return None

    def _record_run_link(self, occurrence: Occurrence, run_id: str) -> None:
        self.current = replace(occurrence, run_id=run_id)
        try:
            self.store.record(self.current)
        except Exception as exc:
            self.fail(exc)
            raise

    def _coalesce_event(self, event: TransferRun | None) -> None:
        """Persist success fan-out even when dispatch is deferred by other work."""
        if event and not event.preview and event.state == TransferState.SUCCEEDED:
            for schedule in self.store.schedules():
                if (
                    schedule.state == ScheduleState.ENABLED
                    and schedule.trigger == Trigger.SUCCESS
                    and schedule.after_profile == event.profile.profile_id
                    and event.run_id not in {schedule.last_event, schedule.event_run}
                ):
                    # One coalescing event slot per schedule, bounded by 128
                    # profiles. Fan-out is serialized rather than silently lost.
                    self.store.save(replace(schedule, event_run=event.run_id))

    def _occurrence_key(self, schedule: Schedule, now: datetime) -> str:
        """Select a durable identity without claiming or advancing any trigger."""
        if schedule.trigger in {Trigger.INTERVAL, Trigger.DAILY}:
            if schedule.next_at and utc(schedule.next_at) <= now:
                return "time:" + schedule.next_at
        elif (
            schedule.trigger == Trigger.LOGIN
            and self.login_key
            and self.login_key != schedule.deferred_login
        ):
            return "login:" + self.login_key
        elif schedule.trigger == Trigger.SUCCESS and schedule.event_run:
            return "event:" + schedule.event_run
        return ""

    def validate(self, schedule: Schedule) -> Schedule:
        """Check the saved profile and resolve the current bound configuration."""
        if self.transfers.profile(schedule.schedule_id) != schedule.profile:
            raise OperationError(Issue.SCHEDULE_PROFILE_CHANGED)
        configs = self.transfers.configurations
        binding = configs.verified_active()
        if not self.matches(
            schedule,
            binding.config_id,
            binding.path,
            binding.cwd,
            binding.source,
            binding.location_context,
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        return schedule

    def advance(
        self, run: TransferRun | None, *, allow_launch: bool = True
    ) -> TransferRun | None:
        """Persist each observed transition; return a real automatic child if any."""
        occurrence = self.current
        if run is None or occurrence is None or run.run_id != occurrence.run_id:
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
            self.current = None
            return run
        except Exception as exc:
            if run.state == TransferState.SUCCEEDED:
                # Keep the active intent for recovery if completion could not
                # be committed. A fallback failure write would mislabel the run.
                self.suspended = True
            else:
                self.fail(exc)
            raise

    def fail(self, error: Exception) -> None:
        """Keep ownership on uncertain child outcomes; stop all further dispatch."""
        issue = error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
        self.transfers.review = None
        if self.current is not None and not self.transfers.active():
            failed = replace(self.current, state=OccurrenceState.FAILED, issue=issue)
            try:
                self.store.record(failed)
            except Exception:
                self.suspended = True
                raise
            self.current = None
        else:
            self.suspended = True
