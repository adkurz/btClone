"""Real provider discovery and revision-bound, mode-preserving remote mutations."""

import queue
import threading
from collections.abc import Collection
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
    validate_parameters,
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

    Drafts stay private. Only publication records intent to modify the original.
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
        self, *, fresh_revision: bool = False
    ) -> tuple[ConfigBinding, dict[str, dict[str, str]], tuple[Remote, ...]]:
        binding = self.service.verified_active(fresh_revision=fresh_revision)
        definitions = self.service.definitions(binding)
        if observe(Path(binding.path)) != binding.observation:
            raise OperationError(Issue.CONFIG_CONFLICT)
        remotes = self.identities.refresh(
            binding.config_id,
            binding.observation.sha256,
            definitions,
            persist=not fresh_revision,
        )
        return binding, definitions, remotes

    def list(self) -> tuple[Remote, ...]:
        return self.snapshot()[2]

    @verified_operation
    def catalog(self) -> ProviderCatalog:
        binding, _, remotes = self.snapshot(fresh_revision=True)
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
        if self.setup is not None:
            raise OperationError(Issue.REMOTE_SETUP)
        active = self.repository.active()
        if active is None:
            self.service.require_idle()
            raise OperationError(Issue.CONFIG_MISSING)
        with (
            config_lease(active.config_id),
            source_snapshot(
                self.service, active, fresh_revision=remote is None
            ) as source,
        ):
            binding = source.context.binding
            definitions = source.definitions()
            remotes = self.identities.refresh(
                binding.config_id,
                binding.observation.sha256,
                definitions,
                persist=binding == active,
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
            validate_parameters(
                provider, parameters, removed, effective, ask_all=ask_all
            )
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
                    root=name,
                ).lineage(name)
            self.service.guards.require_remote_write(
                binding.config_id, {name} if remote else ()
            )
            pending, before = self.transactions.commit.prepare_remote(source)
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
                source.context,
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
            affected = (setup.name,) if setup.name in setup.before else ()
            self.service.guards.require_remote_write(
                setup.launch.binding.config_id, affected
            )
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
                RemoteGraph.build(
                    definitions, self.registry(candidate), root=setup.name
                ).lineage(setup.name)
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
        from btclone.application.remote_draft_publication import publish_setup

        result = publish_setup(self, setup, candidate, definitions)
        self.setup = None
        return result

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
        affected: Collection[str],
        removing: Remote | None = None,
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
        if removing is None:
            self.service.guards.require_remote_write(pending.after.config_id, affected)
        else:
            self.service.guards.require_remote_removal(removing)
        binding = self.service.verified_active()
        if binding != pending.before:
            raise OperationError(Issue.CONFIG_CONFLICT)
        self.transactions.backup_revision(binding)
        if cancellable:
            from btclone.application.remote_oauth import commit_authorization

            commit_authorization(self)
        # Reconciliation couples file bytes and remote UUIDs after write intent.
        view = self.transactions.commit.commit(pending, definitions, remote_draft=True)
        if view.binding is None:
            raise OperationError(Issue.CONFIG_RECOVERY)
        return RemoteResult(view.remote_rows or (), config_view=view)

    def abort(self) -> None:
        setup = self.setup
        if setup is None:
            return
        self.setup = None
        self.transactions.commit.discard_remote(setup.pending)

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
