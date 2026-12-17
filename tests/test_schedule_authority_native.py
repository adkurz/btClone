"""Changed authority is actionable and selectable in both native UI languages."""

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import wx
from native_label_helpers import assert_native_label
from test_scheduling import schedule as schedule

from btclone.domain.configuration import ConfigSourceMode, ConfigState, ConfigView
from btclone.domain.models import Issue, Language
from btclone.domain.scheduling import ScheduleState
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.schedule_dialog import ScheduleDialog
from btclone.ui.scheduling import SchedulingController


@pytest.mark.native
@pytest.mark.parametrize("action", ["cancel", "disable", "enable", "preview"])
def test_schedule_editor_uses_current_source_only_with_consent(
    schedule, action, monkeypatch
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = wx.Frame(None)
    binding = SimpleNamespace(
        config_id=schedule.profile.config_id,
        path=schedule.path,
        cwd=r"C:\selected-directory",
        source=ConfigSourceMode.RCLONE_DEFAULT,
        location_context=(("RCLONE_CONFIG", schedule.path),),
    )
    owner = MagicMock()
    owner.frame = frame
    owner.busy = owner.closing = False
    owner.configuration.current = ConfigView(
        binding, ConfigState.READY, is_preview=action == "preview"
    )
    parent = SimpleNamespace(owner=owner, service=MagicMock(), view=MagicMock())
    parent.view.selected.return_value = schedule.profile
    parent.view.translation = Translation(Language.ENGLISH)
    service = MagicMock()
    service.store.schedules.return_value = (schedule,)
    service.store.history.return_value = ()
    controller = SchedulingController(parent, service)

    def edit(dialog):
        dialog.Show()
        app.Yield()
        if action == "preview":
            assert dialog.enabled.GetValue() and dialog.activation == schedule
            return wx.ID_CANCEL
        assert not dialog.enabled.GetValue()
        assert_native_label(dialog.saved_status)
        assert binding.path in dialog.saved_status.GetValue()
        assert binding.cwd in dialog.saved_status.GetValue()
        if action == "cancel":
            return wx.ID_CANCEL
        dialog.enabled.SetValue(action == "enable")
        dialog.save()
        return wx.ID_OK

    monkeypatch.setattr(ScheduleDialog, "ShowModal", edit)
    try:
        frame.Show()
        controller.open()
        load, show = owner.submit.call_args.args[:2]
        show(load())
        service.store.history.assert_called_once_with(schedule.schedule_id)
        if action in {"cancel", "preview"}:
            assert owner.submit.call_count == 1
            service.save.assert_not_called()
        else:
            owner.submit.call_args.args[0]()
            submitted = service.save.call_args.args[0]
            if action == "enable":
                assert submitted.state == ScheduleState.ENABLED
                assert submitted.matches_binding(binding)
            else:
                assert submitted == replace(schedule, state=ScheduleState.DISABLED)
    finally:
        frame.Destroy()
        app.Yield()
        app.Destroy()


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
        assert not dialog.enabled.GetValue()
        assert not submitted
        dialog.enabled.SetValue(True)
        dialog.save()
        assert len(submitted) == 1 and submitted[0].state == ScheduleState.ENABLED
        dialog.notebook.SetSelection(2)
        dialog.failed(Issue.SCHEDULE_CHANGED)
        assert not dialog.enabled.GetValue() and not dialog.pending
        assert dialog.notebook.GetSelection() == 0
        assert message == dialog.status.text
    finally:
        dialog.Destroy()
        frame.Destroy()
        app.Yield()
        app.Destroy()
