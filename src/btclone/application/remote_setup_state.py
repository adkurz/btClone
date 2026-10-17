"""In-memory bounded continuation; only the nonsecret journal is persistent."""

import time
from dataclasses import dataclass, field, replace

from btclone.domain.configuration import PendingConfig
from btclone.domain.remotes import Provider, Question
from btclone.infrastructure.provider_metadata import option


@dataclass
class Setup:
    pending: PendingConfig
    provider: Provider
    name: str
    before: dict[str, dict[str, str]] = field(repr=False)
    parameters: dict[str, str] = field(repr=False)
    removed: tuple[str, ...]
    identities: tuple[tuple[str, str, str], ...]
    ask_all: bool = False
    question: Question | None = None
    state: str = field(default="", repr=False)
    started: float = field(default_factory=time.monotonic)
    steps: int = 0
    changed_by_backend: set[str] = field(default_factory=lambda: set[str](), repr=False)
    authorizing: bool = False
    defer_save: bool = False
    validated_hash: str = ""
    acknowledge_crypt: bool = False
    edit_advanced: bool = False


def setup_question(raw: object, retry: bool) -> Question:
    """Generated token commands/defaults/choices never cross into UI models."""
    parsed = option(raw)
    if parsed.name in {"config_token", "config_verification_code"}:
        parsed = replace(
            parsed,
            help="",
            default="",
            examples=(),
            exclusive=False,
            sensitive=True,
            private_input=True,
        )
    if parsed.secret:
        parsed = replace(parsed, default="")
    return Question(parsed, retry)
