"""Real provider discovery and revision-bound, mode-preserving remote mutations."""

import queue
import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from btclone.application.config_source_snapshot import source_snapshot
from btclone.application.config_transactions import ConfigTransactions
from btclone.application.configurations import ConfigBindingService
from btclone.application.remote_crypt import (
    RISK_FIELDS,
    require_crypt_consent,
    validate_crypt,
)
from btclone.application.remote_operations import verified_operation
from btclone.application.remote_safety import (
    secure_options,
)
from btclone.application.remote_setup_state import Setup
from btclone.domain.configuration import ConfigBinding, LaunchContext, PendingConfig
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import SINGLE_TARGET, RemoteGraph
from btclone.domain.remotes import (
    Provider,
    ProviderCatalog,
    Question,
    Remote,
    RemoteEditor,
    RemoteResult,
    remote_name,
)
from btclone.infrastructure.config_environment import operation_environment
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.config_runtime import verified_executable
from btclone.infrastructure.owned_files import dispose_leaf
from btclone.infrastructure.provider_metadata import providers
from btclone.infrastructure.remote_repository import RemoteRepository

type _RegistryKey = tuple[str, str, str, tuple[tuple[str, str], ...]]


def _registry_key(context: LaunchContext) -> _RegistryKey:
    return (
        context.executable,
        context.executable_hash,
        context.binding.cwd,
        tuple(sorted(operation_environment(context.binding.location_context).items())),
    )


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
        self.auth_cancel = threading.Event()
        self.auth_urls: queue.Queue[str] = queue.Queue(maxsize=1)
        self.auth_gate = threading.Lock()
        self.auth_committing = threading.Event()
        self._registry_cache: tuple[_RegistryKey, tuple[Provider, ...]] | None = None

    def controller(self, binding: ConfigBinding) -> ConfigController:
        return ConfigController(
            self.service.context(binding),
            self.repository.directory / "config-runtime",
            self.service.cancel,
        )

    def registry(self, binding: ConfigBinding) -> tuple[Provider, ...]:
        """Cache one immutable public schema, never configuration values/secrets.

        Even a cache hit requires held executable validation. Failed queries or
        selection changes evict the entry; schemas never persist to disk. Include
        cwd and the sanitized launch environment for context-dependent defaults.
        """
        context = self.service.context(binding)
        key = _registry_key(context)
        cached = self._registry_cache
        if cached is not None and key == cached[0]:
            try:
                with verified_executable(context, self.service.cancel):
                    return cached[1]
            except Exception:
                self._registry_cache = None
                raise
        self._registry_cache = None
        with self.controller(binding).running() as rc:
            registry = providers(rc.call("config/providers", {}))
        if _registry_key(self.service.context(binding)) != key:
            raise OperationError(Issue.CHANGED)
        self._registry_cache = key, registry
        return registry

    @verified_operation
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

    @verified_operation
    def catalog(self) -> ProviderCatalog:
        binding, _, remotes = self.snapshot()
        registry = self.registry(binding)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        return ProviderCatalog(
            binding.config_id, binding.observation.sha256, registry, remotes
        )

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

    @verified_operation
    def editor(self, remote: Remote, *, diagnostics: bool = False) -> RemoteEditor:
        from btclone.application.remote_editing import editor

        return editor(self, remote, diagnostics)

    @verified_operation
    def begin(
        self,
        name: str,
        backend: str,
        parameters: dict[str, str],
        remote: Remote | None = None,
        removed: tuple[str, ...] = (),
        ask_all: bool = False,
        expected_scope: tuple[str, str] | None = None,
        acknowledge_crypt: bool = False,
        *,
        defer_save: bool = False,
    ) -> RemoteResult:
        active = self.service.verified_active()
        with (
            config_lease(active.config_id),
            source_snapshot(self.service, active) as source,
        ):
            binding = source.context.binding
            definitions = source.definitions()
            remotes = self.identities.refresh(
                binding.config_id, binding.observation.sha256, definitions
            )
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
            if backend == "crypt":
                validate_crypt(
                    name,
                    effective,
                    definitions,
                    self.registry(binding),
                    set(parameters) | set(removed),
                    acknowledge_crypt,
                )
            elif backend in SINGLE_TARGET:
                RemoteGraph.build(
                    {**definitions, name: {**effective, "type": backend}},
                    self.registry(binding),
                ).require_safe()
            self.transactions.backup(binding)
            pending, before = self.transactions.commit.prepare(
                binding,
                Path(binding.path),
                binding.observation.protection,
                None,
                "replace",
                source_snapshot=source,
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
                defer_save=defer_save,
                acknowledge_crypt=acknowledge_crypt,
            )
            self.auth_cancel.clear()
            self.auth_committing.clear()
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

    @verified_operation
    def _step(self, route: str, answer: str | None = None) -> RemoteResult:
        from btclone.application.remote_continuation import step

        return step(self, route, answer)

    def answer(self, question: Question, value: str) -> RemoteResult:
        setup = self.setup
        if setup is None:
            raise OperationError(Issue.REMOTE_SETUP)
        try:
            if question != setup.question:
                raise OperationError(Issue.REMOTE_SETUP)
            question.option.validate(value)
            if not question.option.name.startswith("config_"):
                setup.changed_by_backend.add(question.option.name)
            elif question.option.name in {"config_token", "config_verification_code"}:
                setup.changed_by_backend.add("token")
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

    @verified_operation
    def finish(self, setup: Setup) -> RemoteResult:
        candidate = self.candidate(setup)
        if not candidate.observation.private:
            raise OperationError(Issue.CONFIG_INVALID)
        if (
            setup.validated_hash
            and candidate.observation.sha256 != setup.validated_hash
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)
        definitions = self.service.definitions(candidate)
        if setup.name in definitions:
            secure_options(setup.provider, definitions[setup.name])
            if setup.provider.name == "crypt":
                previous = setup.before.get(setup.name, {})
                require_crypt_consent(
                    {
                        key
                        for key in RISK_FIELDS
                        if definitions[setup.name].get(key) != previous.get(key)
                    },
                    setup.acknowledge_crypt,
                    creating=setup.name not in setup.before,
                )
            if setup.provider.name in SINGLE_TARGET:
                RemoteGraph.build(definitions, self.registry(candidate)).require_safe()
                submitted_target = setup.parameters.get("remote")
                if (
                    submitted_target is not None
                    and definitions[setup.name].get("remote") != submitted_target
                ):
                    raise OperationError(Issue.CONFIG_INVALID)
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
                and key not in setup.changed_by_backend
                and definitions[setup.name].get(key) != value
            ):
                raise OperationError(Issue.CONFIG_INVALID)
        if setup.defer_save:
            if self.auth_cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            setup.question, setup.state = None, ""
            setup.validated_hash = candidate.observation.sha256
            return RemoteResult(ready_to_save=True)
        return self.publish(
            setup.pending,
            candidate,
            definitions,
            setup.identities,
            # All native setup steps may be cancelled, including a provider
            # question after OAuth. Share the existing publication gate.
            cancellable=True,
        )

    def save_setup(self) -> RemoteResult:
        """Publish an explicitly accepted draft, revalidating bytes and protection.

        Authorization completion is not saving. The ready draft stays private
        and cancellable until this call; the existing commit checks the original
        revision and preserves the durable journal on an unknown outcome.
        """
        import time

        setup = self.setup
        if setup is None or not setup.defer_save or not setup.validated_hash:
            raise OperationError(Issue.REMOTE_SETUP)
        try:
            if self.auth_cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            if time.monotonic() - setup.started > 600:
                raise OperationError(Issue.TIMEOUT)
            with config_lease(setup.pending.after.config_id):
                setup.defer_save = False
                return self.finish(setup)
        except Exception:
            self.abort()
            raise

    @verified_operation
    def publish(
        self,
        pending: PendingConfig,
        candidate: ConfigBinding,
        definitions: dict[str, dict[str, str]],
        identities: tuple[tuple[str, str, str], ...],
        *,
        cancellable: bool = False,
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
        if cancellable:
            from btclone.application.remote_oauth import commit_authorization

            commit_authorization(self)
        self.repository.update(pending)
        # From this point uncertainty retains the journal; abort cannot abandon a
        # commit intent. Reconciliation couples file bytes and remote UUIDs.
        self.setup = None
        view = self.transactions.commit.commit(pending, definitions)
        assert view.binding is not None
        return RemoteResult(view.remote_rows or (), config_view=view)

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

    @verified_operation
    def basic(self, action: str, remote: Remote, name: str = "") -> RemoteResult:
        from btclone.application.remote_basics import basic

        return basic(self, action, remote, name)

    @verified_operation
    def dependents(self, remote: Remote) -> tuple[str, ...]:
        binding, definitions, _ = self.snapshot()
        self.selected(remote, binding)
        return RemoteGraph.build(definitions, self.registry(binding)).dependents(
            remote.name
        )
