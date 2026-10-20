"""Recovery text names usable workflows without guessing cloud error causes."""

import pytest

from btclone.domain.models import Issue, Language
from btclone.domain.mounts import MountObservation, MountState
from btclone.infrastructure.localization import Translation
from btclone.ui.mount_guidance import action_text


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("issue", list(Issue))
def test_every_safe_issue_has_localized_action_guidance(language, issue):
    english = action_text(MountObservation("fixture", issue=issue), lambda s: s)
    text = action_text(
        MountObservation("fixture", issue=issue), Translation(language).gettext
    )
    assert text and len(text) > 60
    assert language == Language.ENGLISH or text != english


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_live_config_change_explains_order_and_limits(language):
    _ = Translation(language).gettext
    o = MountObservation(
        "fixture", MountState.NEEDS_ACTION, pid=123, issue=Issue.CONFIG_CONFLICT
    )
    text = action_text(o, _)
    assert (
        "automatisch übernommen"
        if language == Language.GERMAN
        else "handled automatically"
    ) in text
    assert ("Zugriffstoken" if language == Language.GERMAN else "access token") in text
    assert (
        "ursprüngliche Konfiguration"
        if language == Language.GERMAN
        else "original configuration"
    ) in text
    assert (
        "Nach einem sauberen Stopp"
        if language == Language.GERMAN
        else "After a clean stop"
    ) in text
    assert ("allein" if language == Language.GERMAN else "alone") in text
    assert text != action_text(MountObservation("fixture", issue=o.issue), _)
