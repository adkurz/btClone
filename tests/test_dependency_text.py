"""Localized installation presence and failures remain distinct from mounts."""

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation

from btclone.domain.models import Assessment, Issue, State
from btclone.ui.dependency_text import winfsp_details, winfsp_summary
from btclone.ui.messages import issue_text, state_text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("state", list(State))
def test_winfsp_presence_retains_state_version_path_and_errors(language, state):
    _ = CatalogTranslation(language).gettext
    issue = Issue.NONE if state == State.READY else Issue.CHECK_FAILED
    assessment = Assessment(state, issue, path="C:/WinFsp/bin", version="2.1")
    summary = winfsp_summary(assessment, _)
    details = winfsp_details(assessment, _)
    expected = _("Installed") if state == State.READY else state_text(state, _)
    assert summary.startswith(f"WinFsp: {expected}; 2.1")
    assert details.startswith(expected + ";")
    assert assessment.path in details
    for text in (summary, details):
        if issue != Issue.NONE:
            assert issue_text(issue, _) in text
