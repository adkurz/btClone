"""Native mount context actions follow runtime availability."""

from dataclasses import replace
from logging import Logger
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
import wx
from native_context_helpers import context_command

from btclone.domain.models import Issue, Language
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountState,
    WriteStatus,
)
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.frame import MainFrame
from btclone.ui.mount_controller import MountController

pytestmark = pytest.mark.native
PROFILE_ACTIONS = {"edit", "delete", "details", "clear_cache"}
MOUNTED_ONLY_ACTIONS = {"remount", "refresh", "vfs", "forget", "open", "force"}
ACTIVE_ACTIONS = {
    "create",
    "stop",
    "remount",
    "details",
    "force",
    "automatic",
}


def menu_items(menu: wx.Menu, ui: MountController) -> list[tuple[str, bool, str]]:
    keys = {label: key for key, label in ui.captions.items()}
    return [
        (keys[item.GetItemLabel()], item.IsEnabled(), item.GetItemLabel())
        for item in menu.GetMenuItems()
    ]


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.fixture(params=[Language.ENGLISH])
def menu_ui(app, request, monkeypatch):
    frame = MainFrame(Translation(request.param), request.param)

    def dispose():
        frame.Destroy()
        app.Yield()

    request.addfinalizer(dispose)
    profile = MountProfile(*(str(uuid4()) for _ in range(3)), "fixture")
    owner = SimpleNamespace(
        frame=frame,
        operation_activity=OperationActivity(Logger("mount-menu-test")),
        _=frame.translation.gettext,
        busy=False,
        background=False,
        closing=False,
        winfsp_ready=True,
        remotes=SimpleNamespace(ready=True, config_id=profile.config_id),
    )
    controller = MountController(owner, SimpleNamespace(cancel=Event(), processes={}))
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    controller.render(((profile,), ()))
    frame.mounts.table.Select(0)
    frame.mounts.table.Focus(0)
    captured = []

    def capture(menu):
        captured[:] = menu_items(menu, controller)

    monkeypatch.setattr(frame.mounts.table, "PopupMenu", capture)
    frame.Show()
    app.Yield()
    return controller, owner, profile, captured


@pytest.mark.parametrize(
    "state,pid,ready,rc,issue,busy,starting,enabled",
    [
        (
            None,
            None,
            False,
            False,
            Issue.NONE,
            False,
            False,
            {"create", "start", *PROFILE_ACTIONS},
        ),
        (
            MountState.STOPPED,
            None,
            False,
            False,
            Issue.NONE,
            False,
            False,
            {"create", "start", *PROFILE_ACTIONS},
        ),
        (MountState.STARTING, 123, False, False, Issue.NONE, True, True, {"cancel"}),
        (
            MountState.MOUNTED,
            123,
            True,
            True,
            Issue.NONE,
            False,
            False,
            {*ACTIVE_ACTIONS, "open", "refresh", "vfs"},
        ),
        (
            MountState.DEGRADED,
            123,
            False,
            False,
            Issue.NONE,
            False,
            False,
            ACTIVE_ACTIONS,
        ),
        (
            MountState.DEGRADED,
            123,
            True,
            False,
            Issue.NONE,
            False,
            False,
            {*ACTIVE_ACTIONS, "open"},
        ),
        (
            MountState.BLOCKED,
            123,
            True,
            True,
            Issue.MOUNT_WRITES,
            False,
            False,
            {*ACTIVE_ACTIONS, "open", "refresh", "vfs"},
        ),
        (
            MountState.FAILED,
            123,
            False,
            False,
            Issue.MOUNT_START,
            False,
            False,
            ACTIVE_ACTIONS,
        ),
        (
            MountState.FAILED,
            None,
            False,
            False,
            Issue.MOUNT_START,
            False,
            False,
            {"create", "start", *PROFILE_ACTIONS},
        ),
        (
            MountState.STOPPED,
            None,
            False,
            False,
            Issue.MOUNT_RECOVERY,
            False,
            False,
            {"create", "start", "details", "resolve", "clear_cache"},
        ),
        (
            MountState.NEEDS_ACTION,
            None,
            False,
            False,
            Issue.MOUNT_CACHE_REMOVAL,
            False,
            False,
            {"create", "details", "resolve", "clear_cache"},
        ),
        (MountState.STOPPING, 123, True, True, Issue.NONE, True, False, set()),
        (MountState.MOUNTED, 123, True, True, Issue.NONE, True, False, set()),
    ],
)
def test_mount_context_actions_follow_runtime_availability(
    menu_ui, state, pid, ready, rc, issue, busy, starting, enabled
):
    ui, owner, profile, captured = menu_ui
    enabled = set(enabled)
    enabled.discard("resolve")
    enabled.add("details")
    if issue != Issue.NONE:
        enabled.add("resolve")
    if pid:
        ui.service.processes[profile.profile_id] = object()
        enabled.add("force")
    if not busy and issue != Issue.MOUNT_CACHE_REMOVAL:
        enabled.add("automatic")
    if state is not None:
        ui.view.observations[profile.profile_id] = MountObservation(
            profile.profile_id,
            state,
            pid=pid,
            ready=ready,
            rc=rc,
            issue=issue,
            retained=issue in {Issue.MOUNT_RECOVERY, Issue.MOUNT_CACHE_REMOVAL},
        )
    owner.busy = busy
    ui.starting = starting
    hidden = {"start" if pid else "stop", "cancel_stop", "disable"}
    if not ready:
        hidden.update(MOUNTED_ONLY_ACTIONS)
    if not starting:
        hidden.add("cancel")
    ui.context(wx.ContextMenuEvent())
    assert [key for key, _, _ in captured] == [
        key for key in ui.captions if key not in hidden
    ]
    assert {key for key, available, _ in captured if available} == enabled - hidden
    assert wx.Window.FindFocus() == ui.view.table


@pytest.mark.parametrize("state", [MountState.RECOVERING, MountState.NEEDS_ACTION])
@pytest.mark.parametrize("automatic", [False, True])
def test_pending_recovery_can_be_disabled_and_requires_review(
    menu_ui, state, automatic
):
    ui, owner, profile, captured = menu_ui
    ui.render(((replace(profile, automatic_recovery=automatic),), ()))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    ui.view.observations[profile.profile_id] = MountObservation(
        profile.profile_id,
        state,
        issue=Issue.CONFIG_CONFLICT,
        desired=True,
        retained=True,
        automatic=automatic,
    )
    ui.context(wx.ContextMenuEvent())
    actual = {identity for identity, available, _ in captured if available}
    assert {
        key: enabled for key, enabled, _ in captured if key in {"automatic", "disable"}
    } == {"disable" if automatic else "automatic": True}
    assert "start" in actual
    assert "clear_cache" in actual
    assert "edit" not in actual
    assert "delete" not in actual


@pytest.mark.parametrize("busy", [False, True])
@pytest.mark.parametrize(
    "pid,active,action",
    [(None, False, "disable"), (123, True, "disable"), (123, False, "automatic")],
)
def test_recovery_context_action_follows_saved_or_live_state(
    menu_ui, busy, pid, active, action
):
    ui, owner, profile, captured = menu_ui
    item = replace(profile, automatic_recovery=True)
    observation = MountObservation(item.profile_id, pid=pid, automatic=active)
    ui.render(((item,), (observation,)))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    owner.busy = busy
    ui.context(wx.ContextMenuEvent())
    assert {
        key: enabled for key, enabled, _ in captured if key in {"automatic", "disable"}
    } == {action: not busy}


def test_owned_mount_can_stop_during_configuration_readback_failure(menu_ui):
    ui, owner, profile, captured = menu_ui
    owner.remotes.ready = False
    ui.loaded = False
    ui.view.observations.clear()
    ui.service.processes[profile.profile_id] = object()
    ui.context(wx.ContextMenuEvent())

    items = {key: enabled for key, enabled, _ in captured}
    assert "start" not in items and items["stop"]


@pytest.mark.parametrize("background", [False, True])
@pytest.mark.parametrize("closing", [False, True])
def test_edit_stopped_profile_during_other_mount_observation(
    menu_ui, background, closing
):
    ui, owner, profile, captured = menu_ui
    running = replace(profile, profile_id=str(uuid4()), name="running")
    retained = replace(profile, profile_id=str(uuid4()), name="retained")
    ui.render(
        (
            (profile, running, retained),
            (
                MountObservation(running.profile_id, MountState.MOUNTED, pid=123),
                MountObservation(
                    retained.profile_id, MountState.NEEDS_ACTION, retained=True
                ),
            ),
        )
    )
    owner.busy = True
    owner.background = background
    owner.closing = closing
    for index, editable in ((0, background and not closing), (1, False), (2, False)):
        table = ui.view.table
        previous = table.GetFirstSelected()
        if previous >= 0:
            table.Select(previous, False)
        table.Select(index)
        table.Focus(index)
        ui.context(wx.ContextMenuEvent())
        identity = "edit"
        assert (
            dict((item, enabled) for item, enabled, _ in captured)[identity] == editable
        )


def test_empty_mount_list_offers_add_for_keyboard_invocation(menu_ui):
    ui, owner, _profile, captured = menu_ui
    ui.render(((), ()))
    ui.context(wx.ContextMenuEvent())
    assert ui.view.selected() is None
    row_actions = {
        "start",
        "stop",
        "cancel",
        "cancel_stop",
        "automatic",
        "disable",
        *MOUNTED_ONLY_ACTIONS,
    }
    assert row_actions.isdisjoint(key for key, _, _ in captured)
    assert {identity for identity, enabled, _ in captured if enabled} == {"create"}


@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize(
    "state", ["ready", "configuration", "busy", "closing", "loading", "winfsp"]
)
def test_add_keeps_context_caption_and_shares_availability(menu_ui, selected, state):
    ui, owner, _profile, captured = menu_ui
    if not selected:
        ui.render(((), ()))
    if state == "configuration":
        owner.remotes.ready = False
    elif state == "busy":
        owner.busy = True
    elif state == "closing":
        owner.closing = True
    elif state == "loading":
        ui.loaded = False
    elif state == "winfsp":
        owner.winfsp_ready = False
    identity = owner.frame.actions["mount_create"]
    expected_enabled = state in {"ready", "winfsp"}
    ui.enable()
    main_item = owner.frame.new_menu.FindItemById(identity)
    assert main_item.IsEnabled() == expected_enabled
    assert main_item.GetItemLabel().partition("\t")[2] == "Ctrl+M"
    ui.context(wx.ContextMenuEvent())
    assert captured[0][:2] == ("create", expected_enabled)
    assert wx.Window.FindFocus() == ui.view.table


@pytest.mark.parametrize("invocation", ["keyboard", "row", "empty"])
def test_context_add_dispatches_new_profile_with_or_without_selection(
    menu_ui, monkeypatch, invocation
):
    ui, owner, _profile, _captured = menu_ui
    opened = []
    monkeypatch.setattr(ui, "form", lambda profile=None: opened.append(profile))

    def dispatch(menu):
        item = menu.GetMenuItems()[0]
        assert item.GetItemLabel() == ui.captions["create"] and item.IsEnabled()
        assert menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

    monkeypatch.setattr(ui.view.table, "PopupMenu", dispatch)
    event = wx.ContextMenuEvent()
    if invocation != "keyboard":
        rectangle = ui.view.table.GetItemRect(0)
        position = ui.view.table.ClientToScreen(
            wx.Point(rectangle.x + 8, rectangle.y + 8)
            if invocation == "row"
            else wx.Point(-1, -1)
        )
        event = wx.ContextMenuEvent(pos=position)
    ui.context(event)
    assert opened == [None]
    assert (ui.view.selected() is not None) == (invocation != "empty")
    assert wx.Window.FindFocus() == ui.view.table


@pytest.mark.parametrize("action", ["cancel", "cancel_stop"])
@pytest.mark.parametrize("selected", [False, True])
def test_mount_cancellation_remains_reachable_in_context_menu(
    menu_ui, monkeypatch, action, selected
):
    ui, owner, _profile, captured = menu_ui
    if not selected:
        ui.view.table.Select(0, False)
    owner.busy = True
    if action == "cancel":
        ui.starting = True
        cancel = ui.service.cancel
    else:
        cancel = ui.stop_cancel = Event()
    ui.context(wx.ContextMenuEvent())
    assert {
        key: enabled for key, enabled, _ in captured if key in {"cancel", "cancel_stop"}
    } == {action: True}
    assert not cancel.is_set()
    context_command(monkeypatch, ui.view.table, ui.captions[action])
    assert cancel.is_set()
    if action == "cancel_stop":
        assert not ui.service.cancel.is_set()
    ui.context(wx.ContextMenuEvent())
    assert {key for key, _, _ in captured}.isdisjoint({"cancel", "cancel_stop"})
    assert wx.Window.FindFocus() == ui.view.table


@pytest.mark.parametrize("unavailable", ["configuration", "winfsp", "closing"])
def test_unavailable_prerequisites_disable_start(menu_ui, unavailable):
    ui, owner, _profile, captured = menu_ui
    if unavailable == "configuration":
        owner.remotes.ready = False
    elif unavailable == "winfsp":
        owner.winfsp_ready = False
    else:
        owner.closing = True
    ui.context(wx.ContextMenuEvent())
    availability = {identity: enabled for identity, enabled, _ in captured}
    assert not availability["start"]
    assert availability.keys().isdisjoint({"stop", "cancel", "cancel_stop"})


def test_mouse_and_keyboard_target_the_same_row_and_ignore_empty_space(menu_ui):
    ui, owner, profile, captured = menu_ui
    second = MountProfile(str(uuid4()), profile.config_id, profile.remote_id, "running")
    ui.render(
        (
            (profile, second),
            (
                MountObservation(
                    second.profile_id, MountState.MOUNTED, pid=123, ready=True, rc=True
                ),
            ),
        )
    )
    table = ui.view.table
    table.Select(0)
    table.Focus(1)
    ui.context(wx.ContextMenuEvent())
    keyboard = list(captured)
    assert dict((identity, enabled) for identity, enabled, _ in keyboard)["stop"]
    assert ui.view.selected() == second
    table.Select(1, False)
    table.Select(0)
    table.Focus(0)
    ui.context(wx.ContextMenuEvent())
    items = {key: enabled for key, enabled, _ in captured}
    assert "stop" not in items and items["start"]
    rectangle = table.GetItemRect(1)
    position = table.ClientToScreen(wx.Point(rectangle.x + 8, rectangle.y + 8))
    ui.context(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId(), position))
    assert captured == keyboard
    assert ui.view.selected() == second
    position = table.ClientToScreen(wx.Point(8, table.GetClientSize().height - 8))
    ui.context(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId(), position))
    assert ui.view.selected() is None
    assert {identity for identity, enabled, _ in captured if enabled} == {"create"}
    empty = list(captured)
    ui.context(wx.ContextMenuEvent())
    assert ui.view.selected() is None
    assert captured == empty


@pytest.mark.parametrize("busy", [False, True])
def test_unselected_focused_mount_disables_row_actions(menu_ui, busy):
    ui, owner, _profile, captured = menu_ui
    owner.busy = busy
    ui.view.table.Select(0, False)
    assert ui.view.table.GetFocusedItem() == 0
    ui.context(wx.ContextMenuEvent())
    assert {identity for identity, enabled, _ in captured if enabled} == (
        set() if busy else {"create"}
    )
    assert ui.view.selected() is None


def test_force_requires_readiness_in_context_and_ownership_to_dispatch(menu_ui):
    ui, owner, profile, captured = menu_ui
    owner.busy = True
    ui.loaded = False
    ui.service.processes[profile.profile_id] = object()
    action = "force"
    ui.context(wx.ContextMenuEvent())
    assert action not in {key for key, _, _ in captured}
    assert ui.availability(profile)[action]

    ui.service.processes.clear()
    ui.view.observations[profile.profile_id] = MountObservation(
        profile.profile_id, MountState.MOUNTED, pid=123, ready=True
    )
    ui.context(wx.ContextMenuEvent())
    assert not dict((key, enabled) for key, enabled, _ in captured)[action]


@pytest.mark.parametrize("state", ["ready", "busy", "closing", "loading"])
def test_problem_action_availability_tracks_measured_issue(menu_ui, state):
    ui, owner, profile, captured = menu_ui
    owner.busy = state == "busy"
    owner.closing = state == "closing"
    ui.loaded = state != "loading"
    identity = "resolve"
    for issue in (
        None,
        Issue.NONE,
        Issue.CONFIG_CONFLICT,
        Issue.NONE,
        Issue.MOUNT_WRITES,
        Issue.MOUNT_RECOVERY,
        Issue.RC,
        Issue.STATE_STORAGE,
        Issue.NONE,
    ):
        ui.view.observations = (
            {profile.profile_id: MountObservation(profile.profile_id, issue=issue)}
            if issue is not None
            else {}
        )
        ui.context(wx.ContextMenuEvent())
        problem = issue is not None and issue != Issue.NONE
        availability = {key: enabled for key, enabled, _ in captured}
        assert availability[identity] == (problem and state != "closing")
        assert ui.view.selected() == profile
        assert wx.Window.FindFocus() == ui.view.table


@pytest.mark.parametrize(
    "ready,rc,writes,forget",
    [
        (True, True, WriteStatus(0, 0, 0, 0, False), True),
        (True, True, WriteStatus(), False),
        (True, True, WriteStatus(1, 0, 0, 0, False), False),
        (True, True, WriteStatus(0, 1, 0, 0, False), False),
        (True, True, WriteStatus(0, 0, 1, 0, False), False),
        (True, True, WriteStatus(0, 0, 0, 1, False), False),
        (True, True, WriteStatus(0, 0, 0, 0, True), False),
        (False, True, WriteStatus(0, 0, 0, 0, False), False),
        (True, False, WriteStatus(0, 0, 0, 0, False), False),
    ],
)
def test_vfs_actions_require_live_control_and_observed_clear_writes(
    menu_ui, ready, rc, writes, forget
):
    ui, owner, profile, captured = menu_ui
    ui.view.observations[profile.profile_id] = MountObservation(
        profile.profile_id,
        MountState.MOUNTED,
        pid=123,
        ready=ready,
        rc=rc,
        writes=writes,
    )
    ui.context(wx.ContextMenuEvent())
    context = {identity: enabled for identity, enabled, _ in captured}
    if ready:
        assert context["refresh"] == rc
        assert context["vfs"] == rc
        assert context["forget"] == forget
    else:
        assert {"refresh", "vfs", "forget"}.isdisjoint(context)
    assert wx.Window.FindFocus() == ui.view.table
