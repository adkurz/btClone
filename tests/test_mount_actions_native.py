"""Real native problem dialogs preserve focus and route to guarded workflows."""

from dataclasses import replace
from logging import Logger
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import ANY, MagicMock
from uuid import uuid4

import pytest
import wx
from mnemonic_helpers import assert_unique_mnemonics, control_labels
from test_native import pump

from btclone.domain.models import Issue, Language, NotificationMode, OperationError
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountState,
)
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.frame import MainFrame
from btclone.ui.mount_actions import MountActions
from btclone.ui.mount_controller import MountController
from btclone.ui.mount_guidance import action_text
from btclone.ui.tray import TrayIcon

pytestmark = pytest.mark.native


@pytest.fixture(params=[Language.ENGLISH])
def problem_ui(request):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    locale = wx.Locale(wx.LANGUAGE_ENGLISH)
    assert locale.IsOk()
    frame = MainFrame(Translation(request.param), request.param)
    try:
        profile = MountProfile(*(str(uuid4()) for _ in range(3)), "Dropbox fixture")
        owner = SimpleNamespace(
            frame=frame,
            operation_activity=OperationActivity(Logger("problem-test")),
            _=frame.translation.gettext,
            busy=False,
            background=False,
            closing=False,
            winfsp_ready=True,
            service=SimpleNamespace(
                settings=SimpleNamespace(notifications=NotificationMode.QUIET)
            ),
            remotes=SimpleNamespace(
                ready=True, config_id=profile.config_id, enable=MagicMock()
            ),
            configuration=SimpleNamespace(open=MagicMock(), reload=MagicMock()),
            open_installations=MagicMock(),
        )
        controller = MountController(
            owner,
            SimpleNamespace(
                cancel=Event(),
                store=SimpleNamespace(path=Path("C:/fixture/mounts.sqlite3")),
                processes={profile.profile_id: MagicMock()},
            ),
        )
        observation = MountObservation(
            profile.profile_id,
            MountState.NEEDS_ACTION,
            pid=123,
            issue=Issue.CONFIG_CONFLICT,
            ready=True,
            rc=True,
        )
        controller.render(((profile,), (observation,)))
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
        frame.Show()
        app.Yield()
        controller.view.table.Select(0)
        controller.view.table.Focus(0)
        controller.view.table.SetFocus()
        app.Yield()
        yield app, controller, owner, profile, observation
    finally:
        frame.Destroy()
        app.Yield()
        del locale
        app.Destroy()


@pytest.mark.parametrize(
    "action",
    [
        "close",
        "configuration",
        "stop",
        "force",
        "force_remove",
        "check",
        "installations",
        "remotes",
        "retry_live",
        "retry_live_stopped",
        "retry_live_healthy",
        "edit",
    ],
)
@pytest.mark.parametrize("surface", ["main", "context"])
def test_native_problem_review_routes_after_close_and_restores_focus(
    problem_ui, monkeypatch, action, surface
):
    app, ui, owner, profile, observation = problem_ui
    # The same menu command must dispatch after becoming available again.
    ui.render(((profile,), (replace(observation, issue=Issue.NONE),)))
    assert not owner.frame.mount_menu.IsEnabled(owner.frame.actions["mount_resolve"])
    ui.render(((profile,), (observation,)))
    if action == "edit":
        observation = replace(observation, pid=None, issue=Issue.MOUNT_INPUT)
        ui.render(((profile,), (observation,)))
        ui.enable()
    if action == "force_remove":
        observation = replace(
            observation, pid=None, issue=Issue.MOUNT_RECOVERY, retained=True
        )
        ui.render(((profile,), (observation,)))
    calls, failures = [], []
    ui.reload = lambda: calls.append("check")
    ui.handlers["stop"] = lambda event: calls.append("stop")
    retry = MagicMock()
    ui.service.supervisor = SimpleNamespace(retry=retry)
    owner.submit = lambda work, complete, code: work()
    ui.handlers["edit"] = lambda event: calls.append("edit")
    ui.handlers["force"] = lambda event: calls.append("force")
    monkeypatch.setattr(
        MountActions, "force_remove", lambda _, *args: calls.append("force_remove")
    )
    _ = owner._
    labels = {
        "close": wx.ID_CLOSE,
        "configuration": _("Con&figuration..."),
        "stop": _("&Unmount safely..."),
        "force": _("Force s&top..."),
        "force_remove": _("Force remo&ve profile..."),
        "check": _("Check &status"),
        "installations": _("&Installations..."),
        "remotes": _("&Remotes"),
        "retry_live": _("Recheck and reset &attempts"),
        "edit": _("&Edit profile..."),
    }

    def interact():
        dialog = next(
            w
            for w in wx.GetTopLevelWindows()
            if isinstance(w, wx.Dialog) and w.IsModal()
        )
        try:
            assert_unique_mnemonics(control_labels(dialog))
            text = next(w for w in dialog.GetChildren() if isinstance(w, wx.TextCtrl))
            assert wx.Window.FindFocus() == text
            assert not text.IsEditable()
            children = dialog.GetChildren()
            assert isinstance(children[children.index(text) - 1], wx.StaticText)
            assert text.GetValue().startswith(action_text(observation, _))
            assert not calls and not owner.configuration.open.called
            retry.assert_not_called()
            buttons = {w.GetLabel(): w for w in children if isinstance(w, wx.Button)}
            assert (labels["retry_live"] in buttons) == bool(observation.pid)
            button_action = "retry_live" if action.startswith("retry_live") else action
            button = (
                dialog.FindWindowById(wx.ID_CLOSE)
                if action == "close"
                else buttons[labels[button_action]]
            )
            button.GetEventHandler().ProcessEvent(
                wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
            )
            if action == "retry_live_stopped":
                ui.view.observations[profile.profile_id] = replace(
                    observation, pid=None, issue=Issue.MOUNT_RECOVERY, retained=True
                )
            elif action == "retry_live_healthy":
                ui.view.observations[profile.profile_id] = replace(
                    observation, issue=Issue.NONE
                )
        except Exception as exc:
            failures.append(exc)
            dialog.EndModal(wx.ID_CANCEL)

    timeout = wx.CallLater(
        5000,
        lambda: [
            w.EndModal(wx.ID_CANCEL)
            for w in wx.GetTopLevelWindows()
            if isinstance(w, wx.Dialog) and w.IsModal()
        ],
    )
    wx.CallAfter(interact)
    try:
        if surface == "main":
            ui.handlers["resolve"](None)
        else:

            def dispatch(menu):
                menu.ProcessEvent(
                    wx.CommandEvent(
                        wx.EVT_MENU.typeId, owner.frame.actions["mount_resolve"]
                    )
                )

            monkeypatch.setattr(ui.view.table, "PopupMenu", dispatch)
            ui.context(wx.ContextMenuEvent())
    finally:
        timeout.Stop()
    app.Yield()
    assert not failures
    assert calls == (
        [action] if action in {"check", "stop", "force", "force_remove", "edit"} else []
    )
    if action == "retry_live":
        retry.assert_called_once_with(profile.profile_id, live_only=True)
    else:
        retry.assert_not_called()
    assert owner.configuration.open.call_count == (action == "configuration")
    assert owner.configuration.reload.call_count == (action == "configuration")
    assert owner.open_installations.call_count == (action == "installations")
    if action != "remotes":
        assert wx.Window.FindFocus() == ui.view.table
    else:
        assert wx.Window.FindFocus() == owner.frame.remotes.table
    assert ui.view.selected() == profile


@pytest.mark.parametrize("accepted", [False, True])
def test_blocked_safe_unmount_requires_separate_force_stop_consent(
    problem_ui, monkeypatch, accepted
):
    app, ui, owner, profile, observation = problem_ui
    stop = MagicMock(
        side_effect=(
            replace(observation, state=MountState.BLOCKED, issue=Issue.MOUNT_WRITES),
            replace(observation, state=MountState.STOPPED, pid=None, retained=True),
        )
    )
    ui.service.stop = stop
    process = ui.service.processes[profile.profile_id]
    owner.submit = lambda work, complete, code, **kwargs: complete(work())
    ui.reload = lambda: None
    prompts = []

    def confirm(dialog):
        prompts.append(dialog.GetMessage())
        if len(prompts) == 1:
            stop.assert_not_called()
            return wx.ID_YES
        stop.assert_called_once_with(
            profile.profile_id, writers_closed=True, cancel=ANY
        )
        assert profile.name in prompts[-1]
        assert "Changes that have not been uploaded may be lost" in prompts[-1]
        return wx.ID_YES if accepted else wx.ID_NO

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", confirm)
    ui.stop()
    assert len(prompts) == 1
    app.Yield()
    assert len(prompts) == 2
    if accepted:
        pump(app, lambda: process.request_force_stop.called)
        process.request_force_stop.assert_called_once_with()
    else:
        process.request_force_stop.assert_not_called()
    stop.assert_called_once_with(profile.profile_id, writers_closed=True, cancel=ANY)


def test_force_stop_confirmation_does_not_retarget_a_restarted_mount(
    problem_ui, monkeypatch
):
    _, ui, owner, profile, _ = problem_ui
    owner.busy = True
    identity = profile.profile_id
    original = ui.service.processes[identity]
    replacement = MagicMock()

    def confirm(dialog):
        ui.service.processes[identity] = replacement
        return wx.ID_YES

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", confirm)
    ui.force()
    original.request_force_stop.assert_not_called()
    replacement.request_force_stop.assert_not_called()


@pytest.mark.parametrize("retained", [False, True])
def test_remount_waits_for_upload_or_opens_recovery(problem_ui, monkeypatch, retained):
    app, ui, owner, profile, observation = problem_ui
    ui.service.stop = MagicMock(
        return_value=replace(
            observation,
            state=MountState.STOPPED if retained else MountState.BLOCKED,
            pid=None if retained else observation.pid,
            issue=Issue.MOUNT_RECOVERY if retained else Issue.MOUNT_UPLOAD_ACTIVE,
            retained=retained,
        )
    )
    owner.submit = lambda work, complete, code, **kwargs: complete(work())
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: wx.ID_YES)
    ui.resume = MagicMock()
    ui.launch = MagicMock()
    ui.force = MagicMock()
    ui.remount()
    app.Yield()
    ui.launch.assert_not_called()
    ui.force.assert_not_called()
    if retained:
        ui.resume.assert_called_once_with(profile)
    else:
        ui.resume.assert_not_called()


def test_tray_cancellation_completes_unmount_without_force_prompt(
    problem_ui, monkeypatch
):
    app, ui, owner, profile, observation = problem_ui
    owner.mounts = ui
    owner.submit = MagicMock()
    confirm = MagicMock(return_value=wx.ID_YES)
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", confirm)

    def stop(identity, *, writers_closed, cancel):
        assert (identity, writers_closed) == (profile.profile_id, True)
        assert cancel.is_set()
        raise OperationError(Issue.CANCELLED)

    ui.service.stop = stop
    ui.stop()
    work, finished, _ = owner.submit.call_args.args
    owner.busy = True
    desktop = SimpleNamespace(owner=owner, restore=lambda: None)
    menu = TrayIcon.CreatePopupMenu(SimpleNamespace(desktop=desktop))
    try:
        item = next(
            item
            for item in menu.GetMenuItems()
            if item.GetItemLabel() == owner.frame.mount_captions["cancel_stop"]
        )
        assert menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))
        app.Yield()
    finally:
        menu.Destroy()
    assert ui.stop_cancel.is_set()
    assert work() == Issue.CANCELLED
    owner.busy = False
    finished(Issue.CANCELLED)
    app.Yield()
    assert ui.stop_cancel is None
    assert ui.view.observations[profile.profile_id] == observation
    confirm.assert_called_once()


@pytest.mark.parametrize("accepted", [False, True])
def test_force_remove_requires_explicit_consent_for_retained_profile(
    problem_ui, monkeypatch, accepted
):
    _, ui, owner, profile, observation = problem_ui
    ui.service.force_remove = MagicMock()
    owner.submit = lambda work, complete, code, **kwargs: complete(work())
    ui.reload = MagicMock()
    shown = []

    def confirm(dialog):
        shown.append(dialog.GetMessage())
        ui.service.force_remove.assert_not_called()
        assert profile.name in shown[-1]
        assert "all its local cache files" in shown[-1]
        assert "Changes that have not been uploaded will be lost" in shown[-1]
        return wx.ID_YES if accepted else wx.ID_NO

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", confirm)
    actions = MountActions(ui)
    actions.run("force_remove", profile_id=profile.profile_id)
    assert not shown
    ui.render(
        (
            (profile,),
            (
                replace(
                    observation, pid=None, retained=True, issue=Issue.MOUNT_RECOVERY
                ),
            ),
        )
    )
    actions.run("force_remove", profile_id=profile.profile_id)
    assert len(shown) == 1
    assert ui.service.force_remove.call_count == accepted
    assert ui.reload.call_count == accepted
    if accepted:
        ui.service.force_remove.assert_called_once_with(profile.profile_id)


@pytest.mark.parametrize("accepted", [False, True])
def test_delete_cache_requires_consent_for_an_unmounted_profile(
    problem_ui, monkeypatch, accepted
):
    _, ui, owner, profile, observation = problem_ui
    ui.service.clear_cache = MagicMock()
    owner.submit = lambda work, complete, code, **kwargs: complete(work())
    ui.reload = MagicMock()

    def confirm(dialog):
        assert profile.name in dialog.GetMessage()
        assert "will be lost" in dialog.GetMessage()
        assert dialog.GetMessageDialogStyle() & wx.NO_DEFAULT
        ui.service.clear_cache.assert_not_called()
        return wx.ID_YES if accepted else wx.ID_NO

    show = MagicMock(side_effect=confirm)
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: show(dialog))
    event = wx.CommandEvent(
        wx.EVT_MENU.typeId, owner.frame.actions["mount_clear_cache"]
    )
    owner.frame.ProcessEvent(event)
    show.assert_not_called()
    ui.render(((profile,), (replace(observation, pid=None, ready=False, rc=False),)))
    owner.frame.ProcessEvent(event)
    show.assert_called_once()
    assert ui.service.clear_cache.call_count == accepted
    assert ui.reload.call_count == accepted
    if accepted:
        ui.service.clear_cache.assert_called_once_with(profile.profile_id)


def test_background_attention_is_visible_and_clears_without_focus_theft(problem_ui):
    app, ui, owner, profile, observation = problem_ui
    assert (
        owner._("Use Mount > Resolve problem for instructions and recovery actions.")
        in ui.view.attention.text
    )
    ui.render(((profile,), (MountObservation(profile.profile_id, MountState.MOUNTED),)))
    app.Yield()
    assert not ui.view.attention.text
    assert wx.Window.FindFocus() == ui.view.table
    assert ui.view.selected() == profile


def test_problem_details_remain_available_while_mutations_are_busy(
    problem_ui, monkeypatch
):
    _, ui, owner, _, _ = problem_ui
    calls = []
    shown = []
    ui.handlers["stop"] = lambda event: calls.append(event)
    monkeypatch.setattr(wx.Dialog, "ShowModal", lambda dialog: shown.append(dialog))
    owner.busy = True
    ui.enable()
    MountActions(ui).run("stop")
    ui.handlers["resolve"](None)
    assert len(shown) == 1
    assert not calls
    assert not owner.configuration.open.called


@pytest.mark.parametrize("busy", [False, True])
@pytest.mark.parametrize("surface", ["main", "context"])
def test_rc_problem_shows_write_uncertainty_first(
    problem_ui, monkeypatch, busy, surface
):
    _, ui, owner, profile, observation = problem_ui
    owner.busy = busy
    ui.render(
        ((profile,), (replace(observation, state=MountState.DEGRADED, issue=Issue.RC),))
    )
    action = owner.frame.actions["mount_resolve"]
    reviewed = []

    def review(dialog):
        text = next(w for w in dialog.GetChildren() if isinstance(w, wx.TextCtrl))
        assert not text.IsEditable()
        reviewed.append(text.GetValue().split("\n\n", 1)[0])

    def context(menu):
        assert menu.IsEnabled(action)
        menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, action))

    monkeypatch.setattr(wx.Dialog, "ShowModal", review)
    assert owner.frame.GetMenuBar().IsEnabled(action)
    if surface == "main":
        owner.frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, action))
    else:
        monkeypatch.setattr(ui.view.table, "PopupMenu", context)
        ui.context(wx.ContextMenuEvent())
    (summary,) = reviewed
    assert "local rclone control interface" in summary
    assert "rclone may still be writing data or uploading files" in summary


def test_deferred_problem_action_rejects_changed_selection(problem_ui):
    app, ui, owner, profile, _ = problem_ui
    wx.CallAfter(MountActions(ui).run, "configuration", profile_id=profile.profile_id)
    ui.view.table.Select(0, False)
    app.Yield()
    assert not owner.configuration.open.called
    assert not owner.configuration.reload.called


@pytest.mark.parametrize("case", ["cleared", "unobserved", "unselected"])
def test_problem_dialog_rejects_missing_or_cleared_issue(problem_ui, monkeypatch, case):
    _, ui, owner, profile, observation = problem_ui
    if case == "cleared":
        ui.render(((profile,), (replace(observation, issue=Issue.NONE),)))
    elif case == "unobserved":
        ui.render(((profile,), ()))
    else:
        ui.view.table.Select(0, False)
    ui.enable()
    dialogs = []
    monkeypatch.setattr(wx.Dialog, "ShowModal", lambda dialog: dialogs.append(dialog))
    ui.handlers["resolve"](None)
    owner.frame.ProcessEvent(
        wx.CommandEvent(wx.EVT_MENU.typeId, owner.frame.actions["mount_resolve"])
    )
    assert not dialogs
    assert not ui.availability(ui.view.selected())["resolve"]
    assert not owner.frame.mount_menu.IsEnabled(owner.frame.actions["mount_resolve"])
