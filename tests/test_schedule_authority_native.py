"""Changed authority is actionable and selectable in both native UI languages."""

from dataclasses import replace

import pytest
import wx
from test_scheduling import schedule as schedule

from btclone.domain.models import Issue, Language
from btclone.domain.scheduling import ScheduleState
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.schedule_dialog import ScheduleDialog


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_reapproval_guidance_is_selectable_and_requires_deliberate_enable(
    schedule, language
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = wx.Frame(None)
    translation = Translation(language)
    paused = replace(
        schedule,
        state=ScheduleState.PAUSED,
        automatic_run=True,
        issue=Issue.SCHEDULE_CHANGED,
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
        assert message in dialog.history.GetValue()
        assert (
            "Verbindungseinstellungen"
            if language == Language.GERMAN
            else "remote settings"
        ) in message
        assert not dialog.history.IsEditable() and dialog.history.GetName()
        dialog.history.SelectAll()
        assert dialog.history.GetStringSelection() == dialog.history.GetValue()
        assert not dialog.enabled.GetValue() and dialog.automatic.GetValue()
        assert not submitted
        dialog.enabled.SetValue(True)
        dialog.save()
        assert len(submitted) == 1 and submitted[0].state == ScheduleState.ENABLED
        dialog.failed(Issue.SCHEDULE_CHANGED)
        assert not dialog.enabled.GetValue() and not dialog.pending
        assert message == dialog.status.text
    finally:
        dialog.Destroy()
        frame.Destroy()
        app.Yield()
        app.Destroy()
