"""In-memory continuation state for a private, mode-preserving draft."""

import time
from dataclasses import dataclass, field, replace

from btclone.domain.configuration import LaunchContext, PendingConfig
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
    launch: LaunchContext = field(repr=False)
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
    answered_options: set[str] = field(default_factory=lambda: set[str](), repr=False)
    provider_variant: str | None = None

    def parameters_for_step(self, answer: str | None) -> dict[str, str]:
        """Let rclone omit an advanced round only when every field is answered.

        Count the current answer for this request; only retain it after a
        successful response. Hidden/inactive fields cannot open a round. Empty
        optional values supplied by the form are deliberate answers too.
        """
        parameters = dict(self.parameters)
        answered = parameters.keys() | self.answered_options
        variant = (
            self.provider_variant
            if self.provider_variant is not None
            else parameters.get("provider", self.provider.option("provider").default)
        )
        if answer is not None and self.question:
            answered.add(self.question.option.name)
            if self.question.option.name == "provider":
                variant = answer
        if self.ask_all and not any(
            o.advanced
            and not o.hidden
            and (not variant or o.applies_to(variant))
            and o.name not in answered
            for o in self.provider.options
        ):
            # Native ephemeral answer: no config field or continuation state
            # is invented, and post-config/OAuth questions remain rclone-owned.
            parameters["config_fs_advanced"] = "false"
        return parameters

    def accept_answer(self, answer: str) -> None:
        """Remember successful field names, never their private answer values."""
        if self.question:
            self.answered_options.add(self.question.option.name)
            if self.question.option.name == "provider":
                self.provider_variant = answer


def setup_question(raw: object, retry: bool, *, backend: str = "") -> Question:
    """Generated token commands/defaults/choices never cross into UI models."""
    parsed = option(raw, backend=backend)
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
