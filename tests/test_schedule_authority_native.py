"""Changed authority is actionable and selectable in both native UI languages."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest
import wx
from native_label_helpers import assert_native_label
from test_scheduling import schedule as schedule

from btclone.domain.models import Issue, Language
from btclone.domain.scheduling import ScheduleState
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.schedule_dialog import ScheduleDialog


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_reapproval_guidance_is_selectable_and_requires_deliberate_enable(
    schedule, language
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = wx.Frame(None)
    translation = Translation(language)
    old_deadline = datetime(2026, 10, 28, 9, tzinfo=UTC)
    paused = replace(
        schedule,
        state=ScheduleState.PAUSED,
        automatic_run=True,
        issue=Issue.SCHEDULE_CHANGED,
        next_at=old_deadline.isoformat(),
    )
    submitted = []
    dialog = ScheduleDialog(
        frame,
        translation,
        paused,
        (paused.profile,),
        (),
        lambda value, owner: submitted.append(value),
    )
    try:
        frame.Show()
        dialog.Show()
        app.Yield()
        message = issue_text(Issue.SCHEDULE_CHANGED, translation.gettext)
        assert message in dialog.saved_status.GetValue()
        assert translation.time(old_deadline) not in dialog.saved_status.GetValue()
        assert ("remote settings") in message
        assert not dialog.saved_status.IsEditable()
        assert_native_label(dialog.saved_status)
        dialog.saved_status.SelectAll()
        assert (
            dialog.saved_status.GetStringSelection() == dialog.saved_status.GetValue()
        )
        assert not dialog.enabled.GetValue() and dialog.automatic.GetValue()
        assert not submitted
        dialog.enabled.SetValue(True)
        dialog.save()
        assert len(submitted) == 1 and submitted[0].state == ScheduleState.ENABLED
        dialog.notebook.SetSelection(2)
        dialog.failed(Issue.SCHEDULE_CHANGED)
        assert not dialog.enabled.GetValue() and not dialog.pending
        assert dialog.notebook.GetSelection() == 0 and dialog.enabled.HasFocus()
        assert message == dialog.status.text
    finally:
        dialog.Destroy()
        frame.Destroy()
        app.Yield()
        app.Destroy()
