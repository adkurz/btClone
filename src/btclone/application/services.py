"""Preferences and dependency selection independent of wx and Windows adapters."""

from dataclasses import replace

from btclone.domain.hotkeys import Hotkey
from btclone.domain.models import (
    Appearance,
    Assessment,
    DependencyProbe,
    Discovery,
    Issue,
    NotificationMode,
    OperationError,
    QueuePreferences,
    Settings,
    SettingsRepository,
    SizeUnit,
    State,
    TransferLimits,
)


class PreferencesService:
    """Owned by one serialized worker; selection must be validated before saving."""

    def __init__(self, store: SettingsRepository, probe: DependencyProbe) -> None:
        self.store = store
        self.probe = probe
        self.settings = store.load()

    def discover(self, *, rescan: bool = False) -> Discovery:
        """Revalidate the saved choice and search automatically when it is missing.

        Discovery never grants selection authority to a newly found executable.
        Keep the saved choice visible even when it has disappeared from PATH.
        Explicit rescans also find alternatives to existing executables.
        """
        selected = self.settings.selected
        validated = None
        if selected is not None:
            # A missing explicit choice is never replaced by a PATH candidate.
            validated = self.probe.rclone(selected.path)
            if validated.state == State.READY:
                self.settings = self.store.save(
                    replace(self.settings, selected=validated)
                )
            if not rescan and validated.state != State.MISSING:
                return Discovery((validated,), self.probe.winfsp(), validated)
        candidates = [validated] if validated is not None else []
        seen = {candidate.path.casefold() for candidate in candidates}
        for path in self.probe.candidates():
            if path.casefold() not in seen:
                candidates.append(self.probe.rclone(path))
                seen.add(path.casefold())
        return Discovery(tuple(candidates), self.probe.winfsp(), validated)

    def select(self, path: str) -> Assessment:
        validated = self.probe.rclone(path)
        if validated.state != State.READY:
            raise OperationError(validated.issue)
        self.settings = self.store.save(replace(self.settings, selected=validated))
        return validated

    def language(self, language: str) -> Settings:
        self.settings = self.store.save(replace(self.settings, language=language))
        return self.settings

    def desktop(
        self,
        language: str,
        close_to_tray: bool,
        toggle_window_hotkey: str | None = None,
        size_unit: SizeUnit | None = None,
        notifications: NotificationMode | None = None,
        appearance: Appearance | None = None,
        *,
        default_mount_parent: str | None = None,
        transfer_limits: TransferLimits | None = None,
        queue_preferences: QueuePreferences | None = None,
    ) -> Settings:
        """Save the desktop preferences on the serialized worker."""
        original = self.settings
        try:
            hotkey = str(
                Hotkey.parse(
                    toggle_window_hotkey
                    if toggle_window_hotkey is not None
                    else original.toggle_window_hotkey
                )
            )
        except ValueError as exc:
            raise OperationError(Issue.HOTKEY_INVALID) from exc
        draft = replace(
            original,
            language=language,
            close_to_tray=close_to_tray,
            toggle_window_hotkey=hotkey,
            size_unit=size_unit if size_unit is not None else original.size_unit,
            notifications=notifications
            if notifications is not None
            else original.notifications,
            appearance=appearance if appearance is not None else original.appearance,
            default_mount_parent=default_mount_parent
            if default_mount_parent is not None
            else original.default_mount_parent,
            transfer_limits=transfer_limits or original.transfer_limits,
            queue_preferences=queue_preferences or original.queue_preferences,
        )
        self.settings = self.store.save(draft)
        return self.settings
