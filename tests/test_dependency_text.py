"""Localized installation presence and failures remain distinct from mounts."""

import pytest

from btclone.domain.models import Assessment, Issue, Language, State
from btclone.infrastructure.localization import Translation
from btclone.ui.dependency_text import winfsp_details, winfsp_summary
from btclone.ui.messages import issue_text, state_text


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("state", list(State))
def test_winfsp_presence_without_mount_test_notice(language, state):
    _ = Translation(language).gettext
    issue = Issue.NONE if state == State.READY else Issue.CHECK_FAILED
    assessment = Assessment(state, issue, path="C:/WinFsp/bin", version="2.1")
    summary = winfsp_summary(assessment, _)
    details = winfsp_details(assessment, _)
    expected = _("Installed") if state == State.READY else state_text(state, _)
    assert summary.startswith(f"WinFsp: {expected}; 2.1")
    assert details.startswith(expected + ";")
    assert assessment.path in details
    for text in (summary, details):
        assert "mounting not tested" not in text
        assert "Einbindung nicht getestet" not in text
        if issue != Issue.NONE:
            assert issue_text(issue, _) in text
