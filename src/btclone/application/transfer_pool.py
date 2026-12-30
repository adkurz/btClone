"""Bounded worker-owned transfer processes and their launch-time access sets."""

import threading

from btclone.application.remotes import RemoteService
from btclone.application.transfer_safety import _EndpointResolver
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_paths import TransferAccess
from btclone.domain.transfer_queue import QueueEntry
from btclone.domain.transfers import TransferProfile, TransferRun
from btclone.infrastructure.transfer_process import TransferProcess


class TransferPool:
    """Only cancellation requests cross threads. No lock is held for I/O."""

    def __init__(self) -> None:
        self.children: dict[str, TransferProcess] = {}
        self.access: dict[str, TransferAccess] = {}
        self._lock = threading.Lock()
        self.requests: set[str] = set()
        self.last_request: str | None = None

    def add(self, process: TransferProcess, access: TransferAccess) -> None:
        with self._lock:
            key = process.run.run_id
            self.children[key] = process
            self.access[key] = access

    def release(self, key: str) -> None:
        with self._lock:
            del self.children[key]
            del self.access[key]
            self.requests.discard(key)

    def request(self, key: str) -> None:
        with self._lock:
            self.last_request = key
            if key in self.children:
                self.requests.add(key)

    def cancelling(self, key: str) -> bool:
        with self._lock:
            return key in self.requests

    def apply_cancellations(self, all_jobs: bool) -> None:
        for key, process in self.children.items():
            if all_jobs or self.cancelling(key):
                process.request_cancel()

    def runs(self) -> tuple[TransferRun, ...]:
        return tuple(child.run for child in self.children.values())

    def blocker(self, profile: TransferProfile, access: TransferAccess) -> str:
        for key, child in self.children.items():
            same_profile = child.run.profile.profile_id == profile.profile_id
            if same_profile or self.access[key].conflicts(access):
                return key
        return ""

    def choose(
        self,
        remotes: RemoteService,
        cancel: threading.Event,
        entries: tuple[QueueEntry, ...],
        previous: tuple[tuple[str, str], ...],
    ) -> tuple[QueueEntry | None, tuple[tuple[str, str], ...]]:
        """Share one live snapshot for a scan. Launch rechecks the selected job."""
        # Reuse a fully blocked scan only while the same jobs and owners remain.
        if len(previous) == len(entries) and all(
            entry.entry_id == key and owner in self.children
            for entry, (key, owner) in zip(entries, previous, strict=True)
        ):
            return None, previous
        blocked: list[tuple[str, str]] = []
        reserved: list[tuple[str, TransferAccess, str]] = []
        snapshot = None
        for entry in entries:
            if cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            try:
                snapshot = snapshot or remotes.snapshot()
                resolver = _EndpointResolver(remotes, *snapshot, cancel)
                access = resolver.resolve(entry.profile)[-1]
            except OperationError as exc:
                if exc.issue in (Issue.STATE_STORAGE, Issue.CANCELLED):
                    raise
                # Serial preflight classifies any persistent failure.
                access = TransferAccess()
            owner = self.blocker(entry.profile, access)
            if not owner:
                # A reader must not overtake a blocked writer that will produce
                # its input. Pass only jobs independent of the entire prefix.
                owner = next(
                    (
                        cause
                        for profile_id, roots, cause in reserved
                        if profile_id == entry.profile.profile_id
                        or roots.conflicts(access)
                    ),
                    "",
                )
            if not owner:
                return entry, tuple(blocked)
            blocked.append((entry.entry_id, owner))
            reserved.append((entry.profile.profile_id, access, owner))
        return None, tuple(blocked)
