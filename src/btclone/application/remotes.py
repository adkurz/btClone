"""Native remote setup over rclone RC on the selected configuration."""

import queue
import threading

from btclone.application.configurations import ConfigBindingService
from btclone.application.remote_operations import verified_operation
from btclone.application.remote_safety import validate_parameters
from btclone.application.remote_setup_state import Setup
from btclone.domain.configuration import ConfigBinding, ConfigState, LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_graph import RemoteGraph
from btclone.domain.remotes import (
    Provider,
    ProviderCatalog,
    Question,
    Remote,
    RemoteEditor,
    RemoteResult,
    new_remote_name,
    remote_name,
)
from btclone.infrastructure.config_environment import operation_environment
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
    """One continuation at a time, with a fresh controller for each live step."""

    def __init__(self, service: ConfigBindingService) -> None:
        self.service = service
        self.repository = service.repository
        self.identities = RemoteRepository(self.repository)
        self.setup: Setup | None = None
        self.auth_cancel = threading.Event()
        self.auth_urls: queue.Queue[str] = queue.Queue(maxsize=1)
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
        if remote.config_id != binding.config_id or not self.identities.contains(
            remote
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
    ) -> RemoteResult:
        if self.setup is not None:
            raise OperationError(Issue.REMOTE_SETUP)
        self.auth_cancel.clear()
        binding = self.service.verified_active()
        with config_lease(binding.config_id):
            binding, definitions, _ = self.snapshot()
            if expected_scope is not None and expected_scope[0] != binding.config_id:
                raise OperationError(Issue.REMOTE_STALE)
            if remote:
                name = remote_name(name)
                self.selected(remote, binding)
                if name != remote.name or ask_all:
                    raise OperationError(Issue.REMOTE_INPUT)
                backend = definitions[name]["type"]
            else:
                # config/create replaces an existing section with the same name.
                name = new_remote_name(name, definitions)
            provider = self.provider(binding, backend)
            existing = dict(definitions[name]) if remote else {}
            for key in removed:
                existing.pop(key, None)
            validate_parameters(
                provider,
                parameters,
                removed,
                {**existing, **parameters},
                ask_all=ask_all,
            )
            self.setup = Setup(
                provider,
                name,
                dict(parameters),
                removed,
                binding.config_id,
                ask_all and remote is None,
            )
            return self._step(binding, "config/update" if remote else "config/create")

    def _step(
        self, binding: ConfigBinding, route: str, answer: str | None = None
    ) -> RemoteResult:
        from btclone.application.remote_continuation import step

        try:
            return step(self, binding, route, answer)
        except Exception:
            self.setup = None
            raise

    def answer(self, question: Question, value: str) -> RemoteResult:
        setup = self.setup
        if setup is None:
            raise OperationError(Issue.REMOTE_SETUP)
        try:
            if question != setup.question:
                raise OperationError(Issue.REMOTE_SETUP)
            question.option.validate(value)
            with config_lease(setup.config_id):
                binding, definitions, _ = self.snapshot()
                if binding.config_id != setup.config_id or (
                    definitions.get(setup.name, {}).get("type") != setup.provider.name
                ):
                    raise OperationError(Issue.REMOTE_STALE)
                return self._step(binding, "config/update", value)
        except Exception:
            self.setup = None
            raise

    def finish(self, setup: Setup) -> RemoteResult:
        self.setup = None
        result = self.readback()
        if not any(
            remote.name == setup.name and remote.backend == setup.provider.name
            for remote in result.remotes
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        return result

    def readback(self) -> RemoteResult:
        view = self.service.reload()
        if view.state != ConfigState.READY:
            raise OperationError(
                {
                    ConfigState.MISSING: Issue.CONFIG_MISSING,
                    ConfigState.LOCKED: Issue.CONFIG_LOCKED,
                    ConfigState.CHANGED: Issue.CONFIG_CONFLICT,
                    ConfigState.RECOVERY: Issue.CONFIG_RECOVERY,
                }.get(view.state, Issue.CONFIG_INVALID)
            )
        return RemoteResult(view.remote_rows or (), config_view=view)

    def abort(self) -> RemoteResult | None:
        if self.setup is None:
            return None
        self.setup = None
        return self.readback()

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
