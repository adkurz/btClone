"""Last config readback for a running mount."""

from dataclasses import dataclass

from btclone.domain.configuration import ConfigBinding, Observation
from btclone.domain.models import Issue


@dataclass
class LiveConfiguration:
    """Worker-owned state for publishing configuration changes on mount polls."""

    binding: ConfigBinding
    attempted: Observation | None = None
    issue: Issue = Issue.NONE
