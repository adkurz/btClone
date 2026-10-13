"""Phase 1 operations independent of wx and Windows adapter implementations."""

from dataclasses import replace

from rclone_manager.domain.models import (
    Assessment,
    DependencyProbe,
    Discovery,
    Language,
    OperationError,
    Settings,
    SettingsRepository,
    State,
)


class PreferencesService:
    """Owned by one serialized worker; selection must be validated before saving."""

    def __init__(self, store: SettingsRepository, probe: DependencyProbe) -> None:
        self.store = store
        self.probe = probe
        self.settings = store.load()

    def discover(self) -> Discovery:
        selected = self.settings.selected
        if selected is not None:
            # A missing explicit choice is never replaced by a PATH candidate.
            validated = self.probe.rclone(selected.path)
            if validated.state == State.READY:
                self.settings = self.store.save(
                    replace(self.settings, selected=validated)
                )
            return Discovery((validated,), self.probe.winfsp(), validated)
        candidates = tuple(self.probe.rclone(path) for path in self.probe.candidates())
        return Discovery(candidates, self.probe.winfsp(), None)

    def select(self, path: str) -> Assessment:
        validated = self.probe.rclone(path)
        if validated.state != State.READY:
            raise OperationError(validated.issue)
        self.settings = self.store.save(replace(self.settings, selected=validated))
        return validated

    def language(self, language: Language) -> Settings:
        self.settings = self.store.save(replace(self.settings, language=language))
        return self.settings
