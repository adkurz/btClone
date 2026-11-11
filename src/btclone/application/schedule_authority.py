"""Approved remote dependencies stay in memory; only a file revision persists."""

from btclone.application.transfer_safety import prepare
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigBinding
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Schedule


class ScheduleAuthority:
    """Never reconstruct consent from changed definitions after a restart.

    An exact approved file revision can bootstrap session-only evidence. Later
    equivalent token renewals and unrelated edits can advance that revision,
    while changes to any selected remote or wrapper dependency require consent.
    No definitions, token fingerprints or comparison keys enter durable state.
    """

    def __init__(self, transfers: TransferService) -> None:
        self.transfers = transfers
        self._evidence: dict[str, LiveConfiguration] = {}

    def capture(self, schedule: Schedule, binding: ConfigBinding) -> LiveConfiguration:
        """Read chains at Save or an exact-revision session bootstrap."""
        prepared = prepare(
            self.transfers.remotes, schedule.profile, check_command_trust=False
        )
        if prepared.context.binding != binding or prepared.configuration is None:
            raise OperationError(Issue.CONFIG_CONFLICT)
        return prepared.configuration

    def remember(self, schedule_id: str, evidence: LiveConfiguration) -> None:
        """Publish new consent only after its schedule transaction committed."""
        self._evidence[schedule_id] = evidence

    def forget(self, schedule_id: str) -> None:
        self._evidence.pop(schedule_id, None)

    def retain(self, schedule_ids: set[str]) -> None:
        """Keep at most the existing store's 128 schedule entries."""
        self._evidence = {
            key: value for key, value in self._evidence.items() if key in schedule_ids
        }

    def check(self, schedule: Schedule, binding: ConfigBinding) -> str:
        """Require approved dependencies and return the verified file revision."""
        if not schedule.approval_revision:
            raise OperationError(Issue.SCHEDULE_CHANGED)
        revision = binding.observation.sha256
        evidence = self._evidence.get(schedule.schedule_id)
        if evidence is None:
            if revision != schedule.approval_revision:
                raise OperationError(Issue.SCHEDULE_CHANGED)
            evidence = self.capture(schedule, binding)
            self.remember(schedule.schedule_id, evidence)
        elif revision != schedule.approval_revision:
            definitions = self.transfers.configurations.definitions(binding)
            try:
                evidence.require_compatible(definitions)
            except OperationError as exc:
                raise OperationError(Issue.SCHEDULE_CHANGED) from exc
        return revision
