"""Native mount context menus expose only applicable operations in English."""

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
PROFILE_ACTIONS = {"edit", "delete", "details"}
ACTIVE_ACTIONS = {
    "create",
    "stop",
    "remount",
    "details",
    "force",
    "automatic",
}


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
    controller = MountController(owner, SimpleNamespace(cancel=Event()))
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    controller.render(((profile,), ()))
    frame.mounts.table.Select(0)
    frame.mounts.table.Focus(0)
    captured = []

    def capture(menu):
        captured.clear()
        captured.extend(
            (item.GetId(), item.IsEnabled(), item.GetItemLabel())
            for item in menu.GetMenuItems()
        )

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
            MountState.BLOCKED,
            None,
            False,
            False,
            Issue.MOUNT_RECOVERY,
            False,
            False,
            {"create", "start", "details", "resolve"},
        ),
        (MountState.STOPPING, 123, True, True, Issue.NONE, True, False, set()),
        (MountState.MOUNTED, 123, True, True, Issue.NONE, True, False, set()),
    ],
)
def test_context_actions_follow_runtime_availability(
    menu_ui, state, pid, ready, rc, issue, busy, starting, enabled
):
    ui, owner, profile, captured = menu_ui
    enabled = set(enabled)
    enabled.discard("resolve")
    if issue != Issue.NONE and not busy:
        enabled.add("resolve")
    if not busy:
        enabled.add("automatic")
    if state is not None:
        ui.view.observations[profile.profile_id] = MountObservation(
            profile.profile_id, state, pid=pid, ready=ready, rc=rc, issue=issue
        )
    owner.busy = busy
    ui.starting = starting
    ui.context(wx.ContextMenuEvent())
    actions = owner.frame.actions
    actual = {identity: available for identity, available, _ in captured}
    assert actual == {
        actions["mount_" + key]: key in enabled
        for key in enabled
        | PROFILE_ACTIONS
        | {"create"}
        | ({"resolve"} if issue != Issue.NONE else set())
    }
    assert owner.frame.GetMenuBar().FindItemById(actions["mount_create"]) is not None
    assert owner.frame.GetMenuBar().IsEnabled(actions["mount_create"]) == (
        "create" in enabled
    )
    for identity, available in actual.items():
        assert owner.frame.GetMenuBar().IsEnabled(identity) == available
    assert all(label for _, _, label in captured)
    expected = {"edit": "&Edit...", "delete": "&Remove..."}
    labels = {identity: label for identity, _, label in captured}
    start_caption = "&Mount"
    start_id = actions["mount_start"]
    menu_bar = owner.frame.GetMenuBar()
    assert menu_bar.FindItemById(start_id).GetItemLabel() == start_caption
    assert menu_bar.GetMenuLabel(2) == start_caption
    if start_id in labels:
        assert labels[start_id] == start_caption
        assert captured[0][0] == start_id
    stop_id = actions["mount_stop"]
    if stop_id in labels:
        assert captured[0][0] == stop_id
    for key, caption in expected.items():
        identity = actions["mount_" + key]
        assert labels[identity] == caption
        assert owner.frame.GetMenuBar().FindItemById(identity).GetItemLabel() == caption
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
    for key in ("create", "start", "stop", "details", "cancel"):
        assert menu.FindItemById(owner.frame.actions["mount_" + key]) is not None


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
    assert captured == [
        (
            owner.frame.actions["mount_create"],
            True,
            owner.frame.mount_captions["create"],
        )
    ]


@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize(
    "state", ["ready", "configuration", "busy", "closing", "loading", "winfsp"]
)
def test_add_remains_visible_with_shared_caption_and_availability(
    menu_ui, selected, state
):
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
    ui.context(wx.ContextMenuEvent())
    identity = owner.frame.actions["mount_create"]
    item = next(item for item in captured if item[0] == identity)
    expected_caption = "&Add mount...\tCtrl+M"
    assert item == (identity, state in {"ready", "winfsp"}, expected_caption)
    main_item = owner.frame.GetMenuBar().FindItemById(identity)
    assert (main_item.IsEnabled(), main_item.GetItemLabel()) == item[1:]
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
def test_mount_cancellation_remains_reachable_through_menus(
    menu_ui, monkeypatch, surface, action
):
    ui, owner, _profile, _captured = menu_ui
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
def test_unavailable_prerequisites_do_not_offer_start(menu_ui, unavailable):
    ui, owner, _profile, captured = menu_ui
    if unavailable == "configuration":
        owner.remotes.ready = False
    elif unavailable == "winfsp":
        owner.winfsp_ready = False
    else:
        owner.closing = True
    ui.context(wx.ContextMenuEvent())
    identities = {identity for identity, _, _ in captured}
    assert owner.frame.actions["mount_start"] not in identities
    assert owner.frame.actions["mount_cancel"] not in identities
    assert owner.frame.actions["mount_stop"] not in identities
    assert {
        owner.frame.actions["mount_" + key] for key in PROFILE_ACTIONS
    } <= identities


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
    assert keyboard[0][0] == owner.frame.actions["mount_stop"]
    assert ui.view.selected() == second
    table.Select(1, False)
    table.Select(0)
    table.Focus(0)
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
    assert {identity for identity, _, _ in captured} == {
        owner.frame.actions["mount_create"]
    }
    ui.context(wx.ContextMenuEvent())
    assert ui.view.selected() is None
    assert [identity for identity, _, _ in captured] == [
        owner.frame.actions["mount_create"]
    ]


@pytest.mark.parametrize("busy", [False, True])
def test_unselected_focused_mount_does_not_offer_row_actions(menu_ui, busy):
    ui, owner, _profile, captured = menu_ui
    owner.busy = busy
    ui.view.table.Select(0, False)
    assert ui.view.table.GetFocusedItem() == 0
    ui.context(wx.ContextMenuEvent())
    assert captured == [
        (
            owner.frame.actions["mount_create"],
            not busy,
            owner.frame.mount_captions["create"],
        )
    ]
    assert ui.view.selected() is None


@pytest.mark.parametrize("state", ["ready", "busy", "closing", "loading"])
def test_problem_action_visibility_tracks_measured_issue(menu_ui, state):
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
        item = owner.frame.mount_menu.FindItemById(identity)
        assert (item is not None) == problem
        assert (identity in {key for key, _, _ in captured}) == problem
        assert ui.availability(profile)["resolve"] == (problem and state == "ready")
        if item is not None:
            assert item.GetItemLabel() == owner.frame.mount_captions["resolve"]
            assert item.IsEnabled() == (state == "ready")
        assert [
            item.GetItemLabel() for item in owner.frame.mount_menu.GetMenuItems()
        ] == [
            caption
            for key, caption in owner.frame.mount_captions.items()
            if key != "resolve" or problem
        ]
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
        assert (identity in context) == expected
        assert context.get(identity, False) == expected
        assert owner.frame.GetMenuBar().IsEnabled(identity) == expected
    assert wx.Window.FindFocus() == ui.view.table
