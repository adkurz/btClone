"""No-GUI real configuration acceptance probe; output is strictly nonsecret."""

import sys
import threading
from pathlib import Path

from rclone_manager.application.configurations import ConfigBindingService
from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_repository import ConfigRepository
from rclone_manager.infrastructure.credentials import WindowsCredentialStore
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.helper_output import write_result
from rclone_manager.infrastructure.settings import SqliteSettings


def main(directory: str, remote_metadata: bool = False) -> int:
    """Report actual readiness and lazy keyring use, never exception values/locals."""
    try:
        root = Path(directory)
        if not root.is_absolute() or not root.is_dir():
            raise OperationError(Issue.STATE_STORAGE)
        cancel = threading.Event()
        preferences = PreferencesService(
            SqliteSettings(root), WindowsDependencies(cancel)
        )
        selected = preferences.discover().selected
        service = ConfigBindingService(
            ConfigRepository(root),
            WindowsCredentialStore(),
            cancel,
            root / "unused-private",
        )
        service.executable = selected
        view = service.reload(startup=True)
        remote_proof: dict[str, int] = {}
        if remote_metadata and view.state.value == "ready":
            from rclone_manager.application.remotes import RemoteService
            from rclone_manager.domain.remote_graph import RemoteGraph

            remotes = RemoteService(service)
            binding, definitions, rows = remotes.snapshot()
            registry = remotes.registry(binding)
            graph = RemoteGraph.build(definitions, registry)
            graph.require_safe()
            remote_proof = {
                "provider_count": len(registry),
                "remote_count": len(rows),
                "crypt_count": sum(r.backend == "crypt" for r in rows),
                "dependency_edges": sum(t is not None for t in graph.edges.values()),
            }
        write_result(
            {
                "state": view.state.value,
                "protection": view.binding.observation.protection.value
                if view.binding
                else None,
                "keyring_loaded": any(
                    name.startswith("keyring") for name in sys.modules
                ),
                **remote_proof,
            }
        )
        return 0 if view.state.value == "ready" else 1
    except Exception as exc:
        # Static code locations aid package diagnosis without raw exception
        # interpolation, source lines, locals, file/config contents or secrets.
        sites: list[str] = []
        trace = exc.__traceback__
        while trace:
            sites.append(
                f"{Path(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}:{trace.tb_frame.f_code.co_name}"
            )
            trace = trace.tb_next
        write_result(
            {
                "issue": exc.issue.value
                if isinstance(exc, OperationError)
                else "unexpected",
                "type": type(exc).__name__,
                "sites": sites[-8:],
            }
        )
        return 1
