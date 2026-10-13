"""Real provider discovery and revision-bound, mode-preserving remote mutations."""

import re
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from uuid import uuid4

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.configurations import ConfigBindingService
from rclone_manager.application.remote_safety import (
    question_supported,
    secure_options,
    setup_supported,
)
from rclone_manager.domain.configuration import ConfigBinding, PendingConfig
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import (
    Provider,
    ProviderCatalog,
    Question,
    Remote,
    RemoteEditor,
    RemoteResult,
    remote_name,
)
from rclone_manager.infrastructure.config_files import observe
from rclone_manager.infrastructure.config_lock import config_lease
from rclone_manager.infrastructure.config_rc import ConfigController
from rclone_manager.infrastructure.owned_files import dispose_leaf
from rclone_manager.infrastructure.provider_metadata import option, providers, text
from rclone_manager.infrastructure.remote_repository import RemoteRepository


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


class RemoteService:
    """One continuation at a time. No controller stays alive while a dialog waits.

    Candidate writes never touch the bound original. The existing config journal
    retains crash evidence; unfinished setup is explicitly abandoned, not replayed.
    """

    def __init__(self, service: ConfigBindingService) -> None:
        self.service = service
        self.repository = service.repository
        self.identities = RemoteRepository(self.repository)
        self.transactions = ConfigTransactions(service)
        self.setup: Setup | None = None

    def controller(self, binding: ConfigBinding) -> ConfigController:
        return ConfigController(
            self.service.context(binding),
            self.repository.directory / "config-runtime",
            self.service.cancel,
        )

    def registry(self, binding: ConfigBinding) -> tuple[Provider, ...]:
        with self.controller(binding).running() as rc:
            return providers(rc.call("config/providers", {}))

    def snapshot(
        self,
    ) -> tuple[ConfigBinding, dict[str, dict[str, str]], tuple[Remote, ...]]:
        binding = self.service.verified_active()
        definitions = self.service.definitions(binding)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        remotes = self.identities.refresh(
            binding.config_id, binding.observation.sha256, definitions
        )
        return binding, definitions, remotes

    def list(self) -> tuple[Remote, ...]:
        return self.snapshot()[2]

    def catalog(self) -> ProviderCatalog:
        binding = self.service.verified_active()
        registry = self.registry(binding)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        return ProviderCatalog(binding.config_id, binding.observation.sha256, registry)

    def provider(self, binding: ConfigBinding, name: str) -> Provider:
        found = next((p for p in self.registry(binding) if p.name == name), None)
        if found is None:
            raise OperationError(Issue.REMOTE_METADATA)
        return found

    def selected(
        self, remote: Remote, binding: ConfigBinding, *, read_only: bool = False
    ) -> None:
        if (
            remote.config_id != binding.config_id
            or remote.revision != binding.observation.sha256
            or not self.identities.contains(remote)
        ):
            raise OperationError(Issue.REMOTE_STALE)
        if not read_only:
            remote_name(remote.name)

    def editor(self, remote: Remote, *, diagnostics: bool = False) -> RemoteEditor:
        binding, definitions, _ = self.snapshot()
        self.selected(remote, binding, read_only=diagnostics)
        fields = definitions[remote.name]
        if diagnostics:
            return RemoteEditor(
                remote, Provider(remote.backend, "", ()), {}, frozenset(fields)
            )
        provider = self.provider(binding, remote.backend)
        # Secret/unknown options never cross into an editor's existing values.
        values = {
            o.name: fields[o.name]
            for o in provider.options
            if o.name in fields
            and not any(p.secret for p in provider.options if p.name == o.name)
            # Legacy URLs may carry userinfo, signed queries or path tokens even
            # when upstream marks the option public. Keep them without display.
            and not re.search(r"[a-z][a-z0-9+.-]*://", fields[o.name], re.I)
        }
        return RemoteEditor(remote, provider, values, frozenset(fields))

    def begin(
        self,
        name: str,
        backend: str,
        parameters: dict[str, str],
        remote: Remote | None = None,
        removed: tuple[str, ...] = (),
        ask_all: bool = False,
        expected_scope: tuple[str, str] | None = None,
    ) -> RemoteResult:
        active = self.service.verified_active()
        with config_lease(active.config_id):
            binding, definitions, remotes = self.snapshot()
            if expected_scope is not None and expected_scope != (
                binding.config_id,
                binding.observation.sha256,
            ):
                raise OperationError(Issue.REMOTE_STALE)
            name = remote_name(name)
            if remote:
                self.selected(remote, binding)
                if name != remote.name or backend != remote.backend or ask_all:
                    raise OperationError(Issue.REMOTE_INPUT)
            elif name in {r.name for r in remotes}:
                raise OperationError(Issue.REMOTE_INPUT)
            provider = self.provider(binding, backend)
            setup_supported(provider)
            existing = dict(definitions[remote.name]) if remote else {}
            for key in removed:
                existing.pop(key, None)
            effective = {**existing, **parameters}
            variant = effective.get("provider", provider.option("provider").default)
            options = {o.name: o for o in provider.options if o.applies_to(variant)}
            if (
                "type" in (set(parameters) | set(removed))
                or (set(parameters) | set(removed)) - options.keys()
                or set(parameters) & set(removed)
            ):
                raise OperationError(Issue.REMOTE_INPUT)
            for key, value in parameters.items():
                options[key].validate(value)
                if options[key].secret and not value:
                    raise OperationError(Issue.REMOTE_INPUT)
            for o in options.values():
                if o.required and not ask_all and not effective.get(o.name, o.default):
                    raise OperationError(Issue.REMOTE_INPUT)
            secure_options(provider, effective)
            self.transactions.backup(binding)
            pending, before = self.transactions.commit.prepare(
                binding,
                Path(binding.path),
                binding.observation.protection,
                None,
                "replace",
            )
            identities = tuple((r.remote_id, r.name, r.backend) for r in remotes)
            if not remote:
                identities += ((str(uuid4()), name, backend),)
            self.setup = Setup(
                pending,
                provider,
                name,
                before,
                dict(parameters),
                removed,
                identities,
                ask_all and remote is None,
            )
            try:
                return self._step("config/update" if remote else "config/create")
            except Exception:
                self.abort()
                raise

    def candidate(self, setup: Setup) -> ConfigBinding:
        return replace(
            setup.pending.after,
            path=setup.pending.candidate,
            observation=observe(Path(setup.pending.candidate)),
        )

    def _step(self, route: str, answer: str | None = None) -> RemoteResult:
        setup = self.setup
        if setup is None:
            raise OperationError(Issue.REMOTE_SETUP)
        if setup.steps >= 1024 or time.monotonic() - setup.started > 600:
            raise OperationError(Issue.TIMEOUT)
        setup.steps += 1
        opts: dict[str, object] = {"nonInteractive": True, "obscure": True}
        if setup.ask_all and answer is None:
            opts["all"] = True
        if answer is not None:
            opts.update({"continue": True, "state": setup.state, "result": answer})
        values: dict[str, object] = {
            "name": setup.name,
            "parameters": setup.parameters,
            "opt": opts,
        }
        if route == "config/create":
            values["type"] = setup.provider.name
        with self.controller(self.candidate(setup)).running() as rc:
            if setup.removed and answer is None:
                rc.call(
                    "config/unset", {"name": setup.name, "keys": list(setup.removed)}
                )
            raw = rc.call(route, values)
        state = text(raw.get("State", ""), 32768)
        error = text(raw.get("Error", ""))
        if state:
            question = option(raw.get("Option"))
            question_supported(state, question.name)
            setup.state = state
            # Raw rclone errors may echo credentials; expose a safe retry message.
            setup.question = Question(
                replace(question, default="") if question.secret else question,
                bool(error),
            )
            return RemoteResult(question=setup.question)
        if error:
            raise OperationError(Issue.REMOTE_SETUP)
        return self.finish(setup)

    def answer(self, question: Question, value: str) -> RemoteResult:
        setup = self.setup
        if setup is None:
            raise OperationError(Issue.REMOTE_SETUP)
        try:
            if question != setup.question:
                raise OperationError(Issue.REMOTE_SETUP)
            question.option.validate(value)
            secure_options(
                setup.provider,
                {
                    **setup.before.get(setup.name, {}),
                    **setup.parameters,
                    question.option.name: value,
                },
            )
            with config_lease(setup.pending.after.config_id):
                return self._step("config/update", value)
        except Exception:
            self.abort()
            raise

    def finish(self, setup: Setup) -> RemoteResult:
        candidate = self.candidate(setup)
        definitions = self.service.definitions(candidate)
        if setup.name in definitions:
            secure_options(setup.provider, definitions[setup.name])
        if (
            candidate.observation.protection
            != setup.pending.after.observation.protection
            or setup.name not in definitions
            or definitions[setup.name].get("type") != setup.provider.name
            or any(key in definitions[setup.name] for key in setup.removed)
            or {k: v for k, v in definitions.items() if k != setup.name}
            != {k: v for k, v in setup.before.items() if k != setup.name}
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        # Unknown fields and omitted secrets must survive the rclone write.
        for key, value in setup.before.get(setup.name, {}).items():
            if (
                key not in setup.parameters
                and key not in setup.removed
                and definitions[setup.name].get(key) != value
            ):
                raise OperationError(Issue.CONFIG_INVALID)
        return self.publish(setup.pending, candidate, definitions, setup.identities)

    def publish(
        self,
        pending: PendingConfig,
        candidate: ConfigBinding,
        definitions: dict[str, dict[str, str]],
        identities: tuple[tuple[str, str, str], ...],
    ) -> RemoteResult:
        if (
            candidate.observation.protection != pending.after.observation.protection
            or not candidate.observation.private
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        pending = replace(
            pending,
            candidate_hash=candidate.observation.sha256,
            after=replace(
                pending.after,
                observation=replace(
                    candidate.observation,
                    path=pending.after.path,
                    target=pending.after.observation.target,
                ),
            ),
            remote_updates=identities,
        )
        self.repository.update(pending)
        # From this point uncertainty retains the journal; abort cannot abandon a
        # commit intent. Reconciliation couples file bytes and remote UUIDs.
        self.setup = None
        view = self.transactions.commit.commit(pending, definitions)
        assert view.binding is not None
        return RemoteResult(
            self.identities.refresh(
                view.binding.config_id, view.binding.observation.sha256, definitions
            )
        )

    def abort(self) -> None:
        setup = self.setup
        if setup is None:
            return
        self.setup = None
        pending = self.repository.pending()
        if pending is None or pending != setup.pending:
            raise OperationError(Issue.CONFIG_RECOVERY)
        dispose_leaf(Path(pending.candidate))
        self.repository.abandon()

    def basic(self, action: str, remote: Remote, name: str = "") -> RemoteResult:
        from rclone_manager.application.remote_basics import basic

        return basic(self, action, remote, name)
