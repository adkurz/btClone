"""One login batch, using the ordinary validated services and no retained replay."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from btclone.application.mounts import MountService
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountObservation, MountProfile


@dataclass(frozen=True)
class LoginResult:
    configuration: ConfigView
    observations: tuple[MountObservation, ...] = ()


class LoginMounts:
    """Serialized worker operation; login consent does not authorize crash replay."""

    def __init__(self, mounts: MountService) -> None:
        self.mounts = mounts
        self.attempted = False

    def run(
        self,
        expected_config_id: str | None = None,
        *,
        profiles_ready: Callable[[tuple[MountProfile, ...]], None] | None = None,
    ) -> LoginResult:
        """Publish the exact batch's profiles before any process can start."""
        if self.attempted:
            raise OperationError(Issue.LOGIN_STARTUP)
        self.attempted = True
        with self.mounts.launch_scope():
            return self._run(expected_config_id, profiles_ready)

    def _run(
        self,
        expected_config_id: str | None,
        profiles_ready: Callable[[tuple[MountProfile, ...]], None] | None,
    ) -> LoginResult:
        configurations = self.mounts.configurations
        # Rediscover in the actual inherited login environment. Never replay the
        # terminal's saved environment or accept a newly resolved default file.
        view = configurations.reload(startup=True)
        self.mounts.publish_configuration(view)
        if view.state != ConfigState.READY or view.binding is None:
            return LoginResult(view)
        if (
            expected_config_id is not None
            and view.binding.config_id != expected_config_id
        ):
            blocked = replace(view, state=ConfigState.CHANGED, remote_rows=None)
            self.mounts.publish_configuration(blocked)
            return LoginResult(blocked)
        results: list[MountObservation] = []
        with self.mounts.launch_scope():
            profiles = self.mounts.profiles()
            if profiles_ready is not None:
                profiles_ready(profiles)
            for profile in profiles:
                if not profile.automount or profile.config_id != view.binding.config_id:
                    continue
                if configurations.cancel.is_set() or self.mounts.cancel.is_set():
                    break
                try:
                    if self.mounts.store.previous(profile.profile_id) is not None:
                        raise OperationError(Issue.MOUNT_RECOVERY)
                    self.mounts.start(profile.profile_id, reset_cancel=False)
                    observation = self.mounts.supervisor.inspect(profile.profile_id)
                except OperationError as exc:
                    observation = self.mounts.failed_operation(
                        profile.profile_id, exc.issue
                    )
                results.append(observation)
        return LoginResult(view, tuple(results))
