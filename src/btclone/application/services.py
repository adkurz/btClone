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
    Settings,
    SettingsRepository,
    SizeUnit,
    State,
)
from btclone.infrastructure.startup import LoginRegistration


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
        login: bool,
        close_to_tray: bool,
        registration: LoginRegistration | None,
        toggle_window_hotkey: str | None = None,
        size_unit: SizeUnit | None = None,
        notifications: NotificationMode | None = None,
        appearance: Appearance | None = None,
    ) -> Settings:
        """Save explicit consent and compensate failed OS/database updates.

        Registration is never repaired silently at startup. A partial failure is
        reported even if compensation succeeds; the GUI must refresh readback.
        """
        if registration is None and login:
            raise OperationError(Issue.LOGIN_STARTUP)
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
        registered = registration.enabled() if registration else False
        saved = self.store.save(
            replace(
                original,
                language=language,
                login_startup=login,
                close_to_tray=close_to_tray,
                toggle_window_hotkey=hotkey,
                size_unit=size_unit if size_unit is not None else original.size_unit,
                notifications=notifications
                if notifications is not None
                else original.notifications,
                appearance=appearance
                if appearance is not None
                else original.appearance,
            )
        )
        self.settings = saved
        try:
            if registration:
                registration.set_enabled(login)
        except OperationError:
            try:
                if registration:
                    registration.set_enabled(registered)
            finally:
                self.settings = self.store.save(
                    replace(original, revision=saved.revision)
                )
            raise
        return saved
