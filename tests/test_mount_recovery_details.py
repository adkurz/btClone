"""Background recovery faults expose actionable localized details, not only codes."""

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_mount_boundaries import profile

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountState
from btclone.ui.messages import issue_text
from btclone.ui.mount_guidance import action_text
from btclone.ui.mounts_panel import detail_text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    "issue", [Issue.MOUNT_SPACE, Issue.CONFIG_CONFLICT, Issue.STATE_STORAGE]
)
def test_background_fault_details_include_recovery_instructions(language, issue):
    item = profile()
    observation = MountObservation(
        item.profile_id, MountState.NEEDS_ACTION, issue=issue, desired=True
    )
    text = detail_text(
        item, observation, "C:/isolated-cache", CatalogTranslation(language).gettext
    )
    _ = CatalogTranslation(language).gettext
    assert action_text(observation, _) in text
    assert issue_text(issue, _) in text
    assert issue.value in text and item.config_id in text
    assert _("Write-back status unknown") in text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("automatic", [False, True])
@pytest.mark.parametrize("saved", [False, True])
def test_details_distinguish_desired_mount_from_automatic_authority(
    language, automatic, saved
):
    item = profile(automatic_recovery=saved)
    observation = MountObservation(
        item.profile_id, MountState.MOUNTED, desired=True, automatic=automatic
    )
    _ = CatalogTranslation(language).gettext
    text = detail_text(item, observation, "C:/isolated-cache", _)
    enabled = _("Automatic recovery is active for this mount.")
    paused = _("Automatic recovery is inactive for this mount.")
    assert (enabled in text) == automatic
    assert (paused in text) != automatic
    assert (
        _("Automatic recovery is saved as enabled for this profile.") in text
    ) == saved
    assert (
        _("Automatic recovery is saved as disabled for this profile.") in text
    ) != saved
