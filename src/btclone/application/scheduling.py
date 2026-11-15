"""Worker-owned scheduler reusing the real transfer preflight, preview and history."""

from dataclasses import replace
from datetime import UTC, datetime

from btclone.application.schedule_authority import ScheduleAuthority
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
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.windows_clock import WindowsClock


class Scheduler:
    """Only the serialized application worker may call this service.

    An enabled schedule is consent to fresh previews. Automatic execution also
    authorizes the saved profile's overwrites, moves and deletions, including
    while owned mounts run. Background validation still rejects stale authority.
    A paused schedule must be explicitly saved again against the current source.
    """

    def __init__(self, transfers: TransferService, *, login_key: str = "") -> None:
        self.transfers = transfers
        self.store = ScheduleStore(transfers.configurations.repository.directory)
        self.store.recover()
        self.current: Occurrence | None = None
        self.pending_preview: TransferRun | None = None
        self.login_key = login_key
        self.suspended = False
        self.authority = ScheduleAuthority(transfers)
        self.reconcile_profiles()

    def reconcile_profiles(self) -> None:
        """A deleted profile revokes its trigger, without deleting run history.

        Cross-database deletion may fail after the profile commit. Reconcile on
        startup, idle dispatch and Save so the orphan cannot run or occupy quota.
        An unreadable profile store raises instead of guessing an empty set.
        """
        profiles = {p.profile_id for p in self.transfers.profiles()}
        retained: set[str] = set()
        for schedule in self.store.schedules():
            if schedule.schedule_id not in profiles:
                self.store.remove(schedule.schedule_id)
                continue
            retained.add(schedule.schedule_id)
            if schedule.automatic_run and not schedule.approval_revision:
                if schedule.state == ScheduleState.ENABLED:
                    self.pause(schedule, Issue.SCHEDULE_CHANGED)
            elif (
                schedule.trigger == Trigger.SUCCESS
                and schedule.after_profile not in profiles
                and schedule.state == ScheduleState.ENABLED
            ):
                self.pause(schedule, Issue.SCHEDULE_INPUT)
        self.authority.retain(retained)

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
            self.authority.forget(schedule.schedule_id)
            return
        binding = self.transfers.configurations.verified_active()
        if self.transfers.profile(
            schedule.schedule_id
        ) != schedule.profile or not self.matches(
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
        if (
            previous is not None
            and previous.state == ScheduleState.ENABLED
            and previous.automatic_run
            and schedule.automatic_run
            and previous.profile == schedule.profile
        ):
            # Saving timing alone cannot renew authority for hidden target edits.
            # A revoked plan must be explicitly enabled again after the warning.
            try:
                self.validate(previous)
            except OperationError as exc:
                if exc.issue == Issue.SCHEDULE_CHANGED:
                    self.pause(previous, exc.issue)
                raise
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
        evidence = (
            self.authority.capture(schedule, binding)
            if schedule.automatic_run
            else None
        )
        self.store.save(
            replace(
                schedule,
                issue=Issue.NONE,
                event_run="",
                next_at=schedule.following(now or datetime.now(UTC), clock),
                clock_key=clock.key if clock else "",
                approval_revision=binding.observation.sha256 if evidence else "",
            )
        )
        if evidence is not None:
            self.authority.remember(schedule.schedule_id, evidence)
        else:
            self.authority.forget(schedule.schedule_id)
        if self.current is None:
            self.suspended = False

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
    ) -> TransferRun | None:
        """Coalesce overdue time triggers; busy supervisors defer without a queue.

        Event triggers consume only newly observed successful real runs, never
        replay old history after restart. Login keys identify the Windows logon,
        so restarting the application cannot repeat login work in that logon.
        """
        self._coalesce_event(event)
        if not dispatch or self.suspended or self.current or self.transfers.active():
            return None
        # A deferred automatic preview belongs to current above. Only idle,
        # expired manual authority can be released before considering dispatch.
        self.transfers.expire_review()
        if self.transfers.review:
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
                schedule.schedule_id, key, now.isoformat(), OccurrenceState.PREVIEW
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
                run = self.transfers.preview(schedule.schedule_id)
                self.current = replace(occurrence, run_id=run.run_id)
                self.store.record(self.current)
                return run
            except Exception as exc:
                self.fail(exc)
                raise
        return None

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
        elif schedule.trigger == Trigger.LOGIN and self.login_key:
            return "login:" + self.login_key
        elif schedule.trigger == Trigger.SUCCESS and schedule.event_run:
            return "event:" + schedule.event_run
        return ""

    def validate(self, schedule: Schedule) -> Schedule:
        """Resolve the current protection through the existing verified adapters."""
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
        if self.transfers.profile(schedule.schedule_id) != schedule.profile:
            raise OperationError(Issue.TRANSFER_REVIEW)
        if schedule.automatic_run:
            revision = self.authority.check(schedule, binding)
            if revision != schedule.approval_revision:
                schedule = self.store.refresh_approval(schedule, revision)
        # preview/execute additionally validate executable/source, current remote
        # UUIDs and definitions, links, credentials, paths and native reservations.
        return schedule

    def advance(
        self, run: TransferRun | None, *, allow_launch: bool = True
    ) -> TransferRun | None:
        """Persist each observed transition; return a real automatic child if any."""
        if run is None:
            run = self.pending_preview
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
                schedule = self.validate(schedule)
                if schedule.automatic_run and not self.suspended and not allow_launch:
                    # A modal workflow defers dispatch without revoking consent.
                    # Keep the real preview and its original expiry in memory.
                    self.pending_preview = run
                    return None
                if schedule.automatic_run and not self.suspended and allow_launch:
                    # Explicit opt-in authorizes this exact saved profile, also
                    # with live mounts. execute still requires a complete fresh
                    # preview and revalidates source, identities and reservations.
                    started = self.transfers.execute(
                        run.run_id, confirmed=True, mounts_confirmed=True
                    )
                    self.current = replace(
                        occurrence, state=OccurrenceState.RUNNING, run_id=started.run_id
                    )
                    self.pending_preview = None
                    self.store.record(self.current)
                    return started
                terminal = replace(
                    occurrence,
                    state=OccurrenceState.REVIEW,
                    issue=Issue.TRANSFER_REVIEW,
                )
            else:
                succeeded = run.state == TransferState.SUCCEEDED
                if succeeded and schedule.automatic_run and pause_issue is None:
                    try:
                        self.validate(schedule)
                    except OperationError as exc:
                        # Changed authority affects future runs only.
                        pause_issue = exc.issue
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
            self.pending_preview = None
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
        self.pending_preview = None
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
