"""Nonsecret review data for explicitly disposable configuration work files."""

from dataclasses import dataclass
from enum import StrEnum

from btclone.domain.models import Issue


class WorkKind(StrEnum):
    AUTH = "auth"
    SEED = "seed"
    DRAFT = "draft"
    TEST = "test"
    TRANSACTION = "transaction"
    UNKNOWN = "unknown"


class WorkState(StrEnum):
    UNUSED = "unused"
    ACTIVE = "active"
    RECOVERY = "recovery"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ConfigWorkItem:
    """A review snapshot, never deletion authority without fresh validation."""

    path: str
    kind: WorkKind
    state: WorkState
    modified_at: str
    receipt: str = ""
    fingerprint: tuple[str, str] = ("", "")
    history: bool = False

    @property
    def removable(self) -> bool:
        return self.state == WorkState.UNUSED and bool(self.receipt)


@dataclass(frozen=True)
class WorkRemoval:
    """Outcome of rechecking and cleaning one selected work entry."""

    path: str
    issue: Issue
