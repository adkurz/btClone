"""Durable preferences authorize recovery only after a reviewed, owned launch."""

import secrets
import shutil
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from btclone.application.mount_configuration import reconcile
from btclone.domain.models import Issue, OperationError
from btclone.domain.mount_recovery import MAX_ATTEMPTS, RecoveryPolicy, retry_delay
from btclone.domain.mounts import CacheMode, MountObservation, MountState, WriteStatus
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.mount_recovery_store import RecoveryStore

if TYPE_CHECKING:
    from btclone.application.mounts import MountService
    from btclone.domain.configuration import LaunchContext


class MountSupervisor:
    """No process adoption or termination. Popen's retained handle owns identity.

    Job close kills manager-owned children after a manager crash. Another session
    never replays its writes automatically, even if its persisted budget remains.
    Target/cache reservations and handle checks arbitrate stale/live mounts.
    """

    def __init__(self, service: MountService) -> None:
        self.service = service
        self.store = RecoveryStore(service.store)
        self.authorized: dict[str, LaunchContext] = {}
        self.monotonic_due: dict[str, float] = {}

    def pending(self) -> bool:
        return bool(self.authorized)

    def enable(self, identity: str) -> None:
        """Save consent even when stopped; never launch or adopt a retained run."""
        self.pause(identity)
        self.service.store.set_automatic_recovery(identity, True)
        process = self.service.processes.get(identity)
        if process is not None and process.alive():
            self.launched(identity)

    def disable(self, identity: str) -> None:
        """Revoke current authority even if persisting the preference fails."""
        self.revoke(identity)
        self.service.store.set_automatic_recovery(identity, False)
        self.pause(identity)

    def launched(self, identity: str) -> None:
        """Apply saved consent only to an actual new manager-owned launch.

        Automatic relaunches retain their charged budget. A regular start (or
        explicitly reviewed resume) opens a fresh run; reading a saved profile
        after manager restart never calls this method and cannot replay writes.
        """
        policy = self.store.read(identity)
        process = self.service.processes.get(identity)
        enabled = self.service.profile(identity).automatic_recovery
        if enabled:
            # Even an immediately exited child has this run's owned Popen handle.
            if process is None or process.process is None:
                raise OperationError(Issue.MOUNT_BUSY)
            if identity not in self.authorized:
                policy = RecoveryPolicy(True, True)
        self.store.write(identity, replace(policy, desired=True, issue=Issue.NONE))
        if enabled and process is not None:
            self.authorized[identity] = (
                replace(process.context, binding=process.live_configuration.binding)
                if process.live_configuration is not None
                else process.context
            )

    def revoke(self, identity: str) -> None:
        """Disarm replay even if the policy cannot be read or persisted."""
        self.authorized.pop(identity, None)
        self.monotonic_due.pop(identity, None)

    def pause(self, identity: str, *, stopped: bool = False) -> None:
        """Persist before stopping, so a failed stop cannot trigger replay."""
        self.revoke(identity)
        policy = self.store.read(identity)
        self.store.write(
            identity,
            replace(
                policy,
                desired=False if stopped else policy.desired,
                automatic=False,
                due=0,
            ),
        )

    def retry(
        self,
        identity: str,
        *,
        reset_cancel: bool = True,
        recover: bool | None = None,
        live_only: bool = False,
    ) -> MountObservation:
        """Manual reset requires the same reviewed resume consent as Mount."""
        self.pause(identity)
        if live_only:
            # GUI state can become stale while this action waits behind a worker.
            # A health read must never turn into replay or a fresh mount launch.
            policy = self.store.read(identity)
            self.store.write(
                identity,
                replace(policy, automatic=False, attempts=0, due=0, issue=Issue.NONE),
            )
            process = self.service.processes.get(identity)
            if process is not None and process.live_configuration is not None:
                process.live_configuration.attempted = None
                return self.inspect(identity)
            return self.service.inspect(identity)
        self.store.write(identity, RecoveryPolicy(True))
        if identity in self.service.processes:
            return self.service.inspect(identity)
        retained = self.service.store.previous(identity) is not None
        if recover is not None and recover != retained:
            raise OperationError(Issue.MOUNT_RECOVERY)
        try:
            result = self.service.start(
                identity,
                reset_cancel=reset_cancel,
                recover=retained,
            )
            return replace(result, automatic=identity in self.authorized)
        except Exception as exc:
            self.authorized.pop(identity, None)
            self.monotonic_due.pop(identity, None)
            issue = (
                Issue.MOUNT_RECOVERY
                if self.service.store.previous(identity)
                else exc.issue
                if isinstance(exc, OperationError)
                else Issue.UNEXPECTED
            )
            self.store.write(identity, RecoveryPolicy(True, issue=issue))
            self.service.failed_operation(identity, issue)
            raise

    def inspect_all(self) -> tuple[MountObservation, ...]:
        return tuple(self.inspect(p.profile_id) for p in self.service.profiles())

    def inspect(self, identity: str) -> MountObservation:
        """Storage faults revoke replay and invalidate stale measurement claims."""
        try:
            result = self._inspect(identity)
            return replace(result, automatic=identity in self.authorized)
        except OperationError as exc:
            if exc.issue != Issue.STATE_STORAGE:
                raise
            self.authorized.pop(identity, None)
            self.monotonic_due.pop(identity, None)
            previous = self.service.observations.get(
                identity, MountObservation(identity)
            )
            process = self.service.processes.get(identity)
            alive = process is not None and process.alive()
            return replace(
                previous,
                state=MountState.NEEDS_ACTION,
                target=process.target if process else previous.target,
                pid=process.process.pid
                if alive and process and process.process
                else None,
                ready=False,
                rc=False,
                writes=WriteStatus(),
                issue=Issue.STATE_STORAGE,
                retained=not alive,
                retry_at=0,
                automatic=False,
            )

    def _inspect(self, identity: str) -> MountObservation:
        process = self.service.processes.get(identity)
        if process is not None and process.force_requested and not process.alive():
            return self.service.inspect(identity)
        policy = self.store.read(identity)
        context = self.authorized.get(identity)
        if (
            process is not None
            and process.alive()
            and context is not None
            and policy.issue in {Issue.RC, Issue.TIMEOUT, Issue.MOUNT_START}
        ):
            previous = self.service.observations.get(
                identity, MountObservation(identity)
            )
            if (
                policy.attempts >= MAX_ATTEMPTS
                or time.monotonic() < self.monotonic_due.get(identity, 0)
            ):
                return replace(
                    previous,
                    state=MountState.NEEDS_ACTION
                    if policy.attempts >= MAX_ATTEMPTS
                    else MountState.DEGRADED,
                    ready=False,
                    rc=False,
                    writes=WriteStatus(),
                    issue=policy.issue,
                    desired=policy.desired,
                    retry_attempts=policy.attempts,
                    retry_at=policy.due,
                )
        result = self.service.inspect(identity)
        if process is not None and process.force_requested and not process.alive():
            # The force stop can interrupt an in-flight RC check. Reconcile
            # the exit before starting another live check or considering replay.
            return self.service.inspect(identity) if result.pid else result
        if result.pid:
            return self._inspect_live(identity, policy, context, result)
        return self._recover_exited(identity, policy, context, result)

    def _inspect_live(
        self,
        identity: str,
        policy: RecoveryPolicy,
        context: LaunchContext | None,
        result: MountObservation,
    ) -> MountObservation:
        """Observe a live mount; faults can revoke replay but never restart it."""
        process = self.service.processes[identity]
        live = process.live_configuration
        issue = result.issue
        configuration_failed = False
        try:
            if (live is not None and live.issue != Issue.NONE) or observe(
                Path(process.context.binding.path)
            ) != (
                live.binding.observation
                if live is not None
                else process.context.binding.observation
            ):
                binding = reconcile(self.service, process)
                if context is not None:
                    self.authorized[identity] = replace(context, binding=binding)
                result = self.service.inspect(identity)
                issue = result.issue
            if process.profile.vfs.cache_mode != CacheMode.OFF:
                free = shutil.disk_usage(process.cache).free
                if free < max(1, process.profile.vfs.min_free_mib * 1024 * 1024):
                    issue = Issue.MOUNT_SPACE
        except OperationError as exc:
            issue = exc.issue
            configuration_failed = True
        except OSError:
            issue = Issue.CONFIG_ACCESS
            configuration_failed = True
        except Exception:
            # Unexpected refresh failures must revoke replay immediately;
            # retain the original exception for the normal safe presenter.
            self.authorized.pop(identity, None)
            self.monotonic_due.pop(identity, None)
            self.store.write(identity, replace(policy, due=0, issue=Issue.UNEXPECTED))
            raise
        write_failure = result.writes.has_current_failure
        if issue == Issue.NONE and write_failure:
            # RC cannot reliably distinguish authentication from provider or
            # storage errors. Never retry by killing/recreating a live mount.
            issue = Issue.MOUNT_WRITES
        if (
            configuration_failed
            or write_failure
            or issue
            in {
                Issue.CONFIG_CONFLICT,
                Issue.CONFIG_ACCESS,
                Issue.MOUNT_SPACE,
                Issue.MOUNT_WRITES,
            }
        ):
            self.revoke(identity)
            self.store.write(identity, replace(policy, due=0, issue=issue))
            if (
                issue == Issue.MOUNT_WRITES
                and result.state == MountState.MOUNTED
                and result.issue == Issue.NONE
                and result.writes.retry is not None
            ):
                # Rclone handles VFS retries. A write failure still revokes
                # btClone's authority to relaunch an exited mount.
                return replace(
                    result, desired=policy.desired, retry_attempts=policy.attempts
                )
            return replace(
                result,
                state=MountState.NEEDS_ACTION,
                issue=issue,
                desired=policy.desired,
                retry_attempts=policy.attempts,
            )
        # A partial VFS observation can still refresh transfer accounting on
        # each poll when the authenticated controller answers core/stats.
        if context is not None and (
            issue in {Issue.TIMEOUT, Issue.MOUNT_START}
            or (issue == Issue.RC and not result.rc)
        ):
            attempts = min(MAX_ATTEMPTS, policy.attempts + 1)
            delay = retry_delay(attempts, secrets.randbelow(1001) / 1000)
            policy = replace(
                policy, attempts=attempts, due=time.time() + delay, issue=issue
            )
            self.store.write(identity, policy)
            self.monotonic_due[identity] = time.monotonic() + delay
            return replace(
                result,
                state=MountState.DEGRADED,
                desired=policy.desired,
                retry_attempts=attempts,
                retry_at=policy.due,
            )
        # Only a verified healthy mount may clear a previous health fault;
        # a responsive RC endpoint must not erase an unresolved timeout.
        if (
            result.ready
            and issue == Issue.NONE
            and (policy.due or policy.issue != Issue.NONE)
        ):
            self.store.write(identity, replace(policy, due=0, issue=Issue.NONE))
            self.monotonic_due.pop(identity, None)
        return replace(result, desired=policy.desired, retry_attempts=policy.attempts)

    def _recover_exited(
        self,
        identity: str,
        policy: RecoveryPolicy,
        context: LaunchContext | None,
        result: MountObservation,
    ) -> MountObservation:
        """Only an exited mount with retained authority may spend a retry attempt."""
        if result.issue == Issue.MOUNT_CACHE_REMOVAL:
            self.revoke(identity)
            return result
        if not policy.desired:
            return result
        if not policy.automatic or context is None or policy.attempts >= MAX_ATTEMPTS:
            return replace(
                result,
                state=MountState.NEEDS_ACTION,
                desired=True,
                retry_attempts=policy.attempts,
                issue=policy.issue
                if policy.issue != Issue.NONE
                else Issue.MOUNT_RECOVERY,
            )
        # Replay only this run's reviewed or safely reconciled binding. Changes
        # not validated while live require review; no historical definition gate.
        try:
            self.service.revalidate_executable()
            if self.service.configurations.verified_active() != context.binding:
                raise OperationError(Issue.CONFIG_CONFLICT)
        except OperationError as exc:
            return self._blocked(result, policy, exc.issue)
        except Exception:
            self._blocked(result, policy, Issue.UNEXPECTED)
            raise
        if identity not in self.monotonic_due:
            delay = retry_delay(policy.attempts + 1, secrets.randbelow(1001) / 1000)
            policy = replace(
                policy, due=time.time() + delay, issue=Issue.MOUNT_RECOVERY
            )
            self.store.write(identity, policy)
            self.monotonic_due[identity] = time.monotonic() + delay
        if time.monotonic() < self.monotonic_due[identity]:
            return replace(
                result,
                state=MountState.RECOVERING,
                desired=True,
                retry_attempts=policy.attempts,
                retry_at=policy.due,
            )
        # Persist the attempt before touching any process. A crash cannot erase it.
        policy = replace(policy, attempts=policy.attempts + 1, due=0)
        self.store.write(identity, policy)
        self.monotonic_due.pop(identity)
        try:
            result = self.service.start(identity, recover=True)
        except OperationError as exc:
            # Uncertain target/cache, credentials and input errors need action.
            return self._blocked(result, policy, exc.issue)
        except Exception:
            self._blocked(result, policy, Issue.UNEXPECTED)
            raise
        return replace(result, desired=True, retry_attempts=policy.attempts)

    def _blocked(
        self, result: MountObservation, policy: RecoveryPolicy, issue: Issue
    ) -> MountObservation:
        self.authorized.pop(result.profile_id, None)
        self.monotonic_due.pop(result.profile_id, None)
        self.store.write(result.profile_id, replace(policy, due=0, issue=issue))
        return replace(
            result,
            state=MountState.NEEDS_ACTION,
            issue=issue,
            desired=True,
            retry_attempts=policy.attempts,
        )
