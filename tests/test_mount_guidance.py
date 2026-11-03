"""Recovery text names usable workflows without guessing cloud error causes."""

from dataclasses import replace

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountState
from btclone.ui.mount_guidance import action_text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("issue", list(Issue))
def test_every_safe_issue_has_localized_action_guidance(language, issue):
    english = action_text(MountObservation("fixture", issue=issue), lambda s: s)
    text = action_text(
        MountObservation("fixture", issue=issue), CatalogTranslation(language).gettext
    )
    assert text and "%(" not in text
    if language == "de":
        assert text != english


@pytest.mark.parametrize("language", LANGUAGES)
def test_config_conflict_guidance_distinguishes_live_and_stopped_mounts(language):
    _ = CatalogTranslation(language).gettext
    o = MountObservation(
        "fixture", MountState.NEEDS_ACTION, pid=123, issue=Issue.CONFIG_CONFLICT
    )
    text = action_text(o, _)
    assert text and "%(" not in text
    # A faulted mount can retain its process. Change only process presence so
    # the same fault state must select different live/stopped recovery guidance.
    assert text != action_text(replace(o, pid=None), _)
    if language == "de":
        assert text != action_text(o, lambda s: s)
