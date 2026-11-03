"""Recovery text names usable workflows without guessing cloud error causes."""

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
    if language in ("en", "de"):
        assert len(text) > 60
    if language == "de":
        assert text != english


@pytest.mark.parametrize("language", LANGUAGES)
def test_live_config_change_explains_order_and_limits(language):
    _ = CatalogTranslation(language).gettext
    o = MountObservation(
        "fixture", MountState.NEEDS_ACTION, pid=123, issue=Issue.CONFIG_CONFLICT
    )
    text = action_text(o, _)
    expected = "Automatic configuration refresh could not safely resolve this change. Normal access token renewal is handled automatically when the authorization and mounted settings stay unchanged. The source, authorization, target, keys or other settings may have changed, or rclone could not confirm loading the current file. The running mount keeps its original configuration and remains owned by btClone. Automatic recovery is paused. Save and close files, then choose Unmount. If uploads block unmounting, resolve them first. After a clean stop, open Tools > Configuration, choose Reload and review the file and remote. Use Actions > Use reviewed configuration if the source or protection changed. Then mount again. Checking status or reloading alone does not apply changed settings to a running mount."
    assert text == _(expected)
    assert text != action_text(MountObservation("fixture", issue=o.issue), _)
