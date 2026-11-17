"""Native mount menus share their entries and enable applicable operations."""

from dataclasses import replace
from logging import Logger
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
import wx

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
ACTIVE_ACTIONS = {
    "create",
    "stop",
    "remount",
    "details",
    "force",
    "automatic",
}


def menu_items(menu: wx.Menu) -> list[tuple[int, bool, str]]:
    return [
        (item.GetId(), item.IsEnabled(), item.GetItemLabel())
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
        captured[:] = menu_items(menu)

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
def test_mount_menus_share_profile_actions_and_follow_runtime_availability(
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
    frame = owner.frame
    frame.ProcessEvent(wx.MenuEvent(wx.EVT_MENU_OPEN.typeId, menu=frame.mount_menu))
    hidden = "start" if pid else "stop"
    expected_ids = [
        frame.actions["mount_" + key]
        for key in frame.mount_captions
        if key not in {"create", hidden}
    ]
    assert [identity for identity, _, _ in menu_items(frame.mount_menu)] == expected_ids
    ui.context(wx.ContextMenuEvent())
    assert captured[1:] == menu_items(frame.mount_menu)
    assert {identity for identity, available, _ in captured if available} == {
        frame.actions["mount_" + key] for key in enabled
    }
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
    assert (owner.frame.actions["mount_disable"] in actual) == automatic
    assert owner.frame.actions["mount_start"] in actual
    assert owner.frame.actions["mount_clear_cache"] in actual
    assert owner.frame.actions["mount_edit"] not in actual
    assert owner.frame.actions["mount_delete"] not in actual


@pytest.mark.parametrize("pid", [None, 123])
def test_saved_preference_can_be_disabled_while_stopped_or_paused(menu_ui, pid):
    ui, owner, profile, captured = menu_ui
    item = replace(profile, automatic_recovery=True)
    observation = MountObservation(item.profile_id, pid=pid)
    ui.render(((item,), (observation,)))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    ui.context(wx.ContextMenuEvent())
    enabled = {identity for identity, available, _ in captured if available}
    assert owner.frame.actions["mount_disable"] in enabled
    assert (owner.frame.actions["mount_automatic"] in enabled) == bool(pid)


def test_mount_tab_uses_menus_without_action_buttons(menu_ui):
    ui, owner, _profile, _captured = menu_ui
    assert not any(isinstance(child, wx.Button) for child in ui.view.GetChildren())
    menu = owner.frame.GetMenuBar()
    assert "mount_retry" not in owner.frame.actions
    for key in ("create", "details", "cancel"):
        assert menu.FindItemById(owner.frame.actions["mount_" + key]) is not None


def test_owned_mount_can_stop_during_configuration_readback_failure(menu_ui):
    ui, owner, profile, captured = menu_ui
    owner.remotes.ready = False
    ui.loaded = False
    ui.view.observations.clear()
    ui.service.processes[profile.profile_id] = object()
    ui.context(wx.ContextMenuEvent())

    assert captured[1:] == menu_items(owner.frame.mount_menu)
    assert owner.frame.GetMenuBar().IsEnabled(owner.frame.actions["mount_stop"])
    assert (
        owner.frame.GetMenuBar().FindItemById(owner.frame.actions["mount_start"])
        is None
    )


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
        identity = owner.frame.actions["mount_edit"]
        assert owner.frame.GetMenuBar().IsEnabled(identity) == editable
        assert (
            dict((item, enabled) for item, enabled, _ in captured)[identity] == editable
        )


def test_empty_mount_list_offers_add_for_keyboard_invocation(menu_ui):
    ui, owner, _profile, captured = menu_ui
    ui.render(((), ()))
    ui.context(wx.ContextMenuEvent())
    assert ui.view.selected() is None
    assert captured[1:] == menu_items(owner.frame.mount_menu)
    assert all(
        owner.frame.GetMenuBar().FindItemById(owner.frame.actions["mount_" + key])
        is None
        for key in ("start", "stop")
    )
    assert {identity for identity, enabled, _ in captured if enabled} == {
        owner.frame.actions["mount_create"]
    }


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
    owner.frame.ProcessEvent(
        wx.MenuEvent(wx.EVT_MENU_OPEN.typeId, menu=owner.frame.new_menu)
    )
    main_item = owner.frame.new_menu.FindItemById(identity)
    assert main_item.IsEnabled() == expected_enabled
    assert main_item.GetItemLabel().partition("\t")[2] == "Ctrl+M"
    ui.context(wx.ContextMenuEvent())
    assert captured[0] == (identity, expected_enabled, "&Add mount...\tCtrl+M")
    assert wx.Window.FindFocus() == ui.view.table


@pytest.mark.parametrize("invocation", ["keyboard", "row", "empty"])
def test_context_add_dispatches_new_profile_with_or_without_selection(
    menu_ui, monkeypatch, invocation
):
    ui, owner, _profile, _captured = menu_ui
    opened = []
    monkeypatch.setattr(ui, "form", lambda profile=None: opened.append(profile))
    identity = owner.frame.actions["mount_create"]

    def dispatch(menu):
        assert menu.FindItemById(identity).IsEnabled()
        assert menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, identity))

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


@pytest.mark.parametrize("surface", ["main", "context"])
@pytest.mark.parametrize("action", ["cancel", "cancel_stop"])
@pytest.mark.parametrize("selected", [False, True])
def test_mount_cancellation_remains_reachable_through_menus(
    menu_ui, monkeypatch, surface, action, selected
):
    ui, owner, _profile, _captured = menu_ui
    if not selected:
        ui.view.table.Select(0, False)
    owner.busy = True
    if action == "cancel":
        ui.starting = True
        cancel = ui.service.cancel
    else:
        cancel = ui.stop_cancel = Event()
    ui.enable()
    identity = owner.frame.actions["mount_" + action]
    assert owner.frame.GetMenuBar().IsEnabled(identity)
    assert not cancel.is_set()
    ui.view.table.SetFocus()

    def dispatch(target):
        if isinstance(target, wx.Menu):
            assert target.IsEnabled(identity)
        event = wx.CommandEvent(wx.EVT_MENU.typeId, identity)
        assert target.ProcessEvent(event)

    if surface == "context":
        monkeypatch.setattr(ui.view.table, "PopupMenu", dispatch)
        ui.context(wx.ContextMenuEvent())
    else:
        dispatch(owner.frame.GetEventHandler())
    assert cancel.is_set()
    if action == "cancel_stop":
        assert not ui.service.cancel.is_set()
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
    assert captured[1:] == menu_items(owner.frame.mount_menu)
    availability = {identity: enabled for identity, enabled, _ in captured}
    for key in ("start", "cancel"):
        assert not availability[owner.frame.actions["mount_" + key]]
    assert owner.frame.actions["mount_stop"] not in availability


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
    assert dict((identity, enabled) for identity, enabled, _ in keyboard)[
        owner.frame.actions["mount_stop"]
    ]
    assert ui.view.selected() == second
    table.Select(1, False)
    table.Select(0)
    table.Focus(0)
    menu = owner.frame.mount_menu
    assert menu.FindItemById(owner.frame.actions["mount_stop"]) is None
    assert menu.IsEnabled(owner.frame.actions["mount_start"])
    rectangle = table.GetItemRect(1)
    position = table.ClientToScreen(wx.Point(rectangle.x + 8, rectangle.y + 8))
    ui.context(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId(), position))
    assert captured == keyboard
    assert ui.view.selected() == second
    position = table.ClientToScreen(wx.Point(8, table.GetClientSize().height - 8))
    ui.context(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, table.GetId(), position))
    assert ui.view.selected() is None
    assert {identity for identity, enabled, _ in captured if enabled} == {
        owner.frame.actions["mount_create"]
    }
    empty = list(captured)
    assert empty[1:] == menu_items(owner.frame.mount_menu)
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
    assert captured[1:] == menu_items(owner.frame.mount_menu)
    assert {identity for identity, enabled, _ in captured if enabled} == (
        set() if busy else {owner.frame.actions["mount_create"]}
    )
    assert ui.view.selected() is None


def test_force_uses_owned_launch_even_without_an_observed_pid(menu_ui):
    ui, owner, profile, captured = menu_ui
    owner.busy = True
    ui.loaded = False
    ui.service.processes[profile.profile_id] = object()
    action = owner.frame.actions["mount_force"]
    ui.menu_opened(wx.MenuEvent(wx.EVT_MENU_OPEN.typeId, menu=owner.frame.mount_menu))
    assert owner.frame.GetMenuBar().IsEnabled(action)
    ui.context(wx.ContextMenuEvent())
    assert any(identity == action and enabled for identity, enabled, _ in captured)

    ui.service.processes.clear()
    ui.view.observations[profile.profile_id] = MountObservation(
        profile.profile_id, MountState.DEGRADED, pid=123, issue=Issue.RC
    )
    ui.menu_opened(wx.MenuEvent(wx.EVT_MENU_OPEN.typeId, menu=owner.frame.mount_menu))
    assert not owner.frame.GetMenuBar().IsEnabled(action)


@pytest.mark.parametrize("state", ["ready", "busy", "closing", "loading"])
def test_problem_action_availability_tracks_measured_issue(menu_ui, state):
    ui, owner, profile, captured = menu_ui
    owner.busy = state == "busy"
    owner.closing = state == "closing"
    ui.loaded = state != "loading"
    identity = owner.frame.actions["mount_resolve"]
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
        assert captured[1:] == menu_items(owner.frame.mount_menu)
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
    for action, expected in (("vfs", rc), ("forget", forget)):
        identity = owner.frame.actions["mount_" + action]
        assert context[identity] == expected
        assert owner.frame.GetMenuBar().IsEnabled(identity) == expected
    assert wx.Window.FindFocus() == ui.view.table
