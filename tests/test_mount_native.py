"""Real source/protection matrix for worker delivery, live refresh and safe Exit."""

from dataclasses import replace
from itertools import product
from pathlib import Path
from pprint import pformat
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import MOUNT_CASES, UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_live_configuration import token as oauth_token
from test_native import pump

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, NotificationMode, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.infrastructure.config_runtime import command
from btclone.ui.mount_actions import MountActions
from btclone.ui.mount_form import MountForm
from btclone.ui.mount_guidance import action_text


def test_native_mount_matrix_preserves_source_protection_pairs_in_english():
    """Retain all safety-relevant pairs without non-English UI variants."""
    assert len(MOUNT_CASES) == len(set(product(ConfigSourceMode, ConfigProtectionMode)))
    assert {(source, mode) for source, mode, _ in MOUNT_CASES} == set(
        product(ConfigSourceMode, ConfigProtectionMode)
    )
    assert {language for _, _, language in MOUNT_CASES} == {Language.ENGLISH}
    assert set(UI_CASES) < set(MOUNT_CASES)
    assert {mode for _, mode, _ in UI_CASES} == set(ConfigProtectionMode)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", MOUNT_CASES)
def test_remove_crypt_while_its_base_is_mounted(native_mount, monkeypatch, mode):
    state = native_mount
    owner, mounts, remotes = state.owner, state.mounts, state.remotes
    frame, panel = owner.frame, owner.frame.remotes

    def setup():
        (state.backend / "payload.txt").write_bytes(b"base mount remains readable")
        result = remotes.begin(
            "vault",
            "crypt",
            {"remote": f"disk:{state.root / 'crypt-content'}", "password": "Fixture!"},
            acknowledge_crypt=True,
        )
        disk = next(r for r in result.remotes if r.name == "disk")
        profile = MountProfile(
            str(uuid4()), disk.config_id, disk.remote_id, "Base", str(state.backend)
        )
        mounts.save(profile)
        assert mounts.start(profile.profile_id).ready
        binding = state.config.verified_active()
        return (
            profile,
            mounts.processes[profile.profile_id],
            state.config.definitions(binding),
            Path(binding.path).read_bytes(),
        )

    profile, process, definitions, before = state.read_on_worker(setup, timeout=40)
    owner.configuration.reload()
    pump(
        state.app, lambda: not owner.busy and any(r.name == "vault" for r in panel.rows)
    )
    frame.notebook.SetSelection(frame.notebook.FindPage(panel))
    selected = panel.table.GetFirstSelected()
    if selected >= 0:
        panel.table.Select(selected, False)
    row = next(i for i, remote in enumerate(panel.rows) if remote.name == "vault")
    panel.table.Select(row)
    panel.table.Focus(row)
    panel.table.SetFocus()
    monkeypatch.setattr("btclone.ui.remote_workflows.confirmation", lambda *args: True)
    frame.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions["remote_delete"])
    )
    pump(
        state.app, lambda: not owner.busy and all(r.name != "vault" for r in panel.rows)
    )

    def verify():
        binding = state.config.verified_active()
        assert binding.observation.protection == mode
        assert state.config.definitions(binding) == {
            name: fields for name, fields in definitions.items() if name != "vault"
        }
        assert any(
            Path(backup.path).read_bytes() == before
            for backup in state.config.repository.backups()
        )
        assert mounts.processes[profile.profile_id] is process and process.alive()
        assert (Path(process.target + "\\") / "payload.txt").read_bytes() == (
            b"base mount remains readable"
        )

    state.read_on_worker(verify)
    stopped = state.read_on_worker(
        lambda: mounts.stop(profile.profile_id, writers_closed=True), timeout=25
    )
    assert stopped.state == MountState.STOPPED


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize(
    "source,mode,language",
    [
        pytest.param(source, mode, language, id=f"{source}-{mode}-{language}")
        for source, mode, language in MOUNT_CASES
    ],
)
def test_native_mount_profile_worker_and_exit(native_mount, monkeypatch, language):
    """Retain real UI/service interaction once per source/protection pair."""
    app, config, remotes = native_mount.app, native_mount.config, native_mount.remotes
    owner, mounts = native_mount.owner, native_mount.mounts
    frame, ui = owner.frame, owner.mounts
    owner.service.settings = replace(
        owner.service.settings, notifications=NotificationMode.ALL
    )
    tray = owner.desktop.tray
    assert tray.installed
    balloon = Mock()
    monkeypatch.setattr(tray, "ShowBalloon", balloon)
    backend = native_mount.backend
    errors, details, confirmed = (
        native_mount.errors,
        native_mount.details,
        native_mount.confirmed,
    )
    read_on_worker = native_mount.read_on_worker
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
    app.Yield()
    frame.remotes.table.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() == frame.remotes.table, pformat(
        focus_state(frame.remotes.table)
    )
    original_modal = MountForm.ShowModal

    def create_modal(dialog):
        dialog.fields["name"].ChangeValue("native fixture")
        dialog.fields["subpath"].ChangeValue(str(backend))
        dialog.target_type.SetSelection(0)
        dialog.target_changed()
        assert not dialog.automatic_recovery.GetValue()
        assert dialog.automatic_recovery.GetLabel()
        dialog.automatic_recovery.SetValue(True)
        wx.CallAfter(dialog.save, wx.CommandEvent())
        return original_modal(dialog)

    monkeypatch.setattr(MountForm, "ShowModal", create_modal)
    ui.create()
    pump(app, lambda: not owner.busy and len(frame.mounts.rows) == 1)
    item = frame.mounts.rows[0]
    assert item.automatic_recovery
    assert read_on_worker(mounts.profiles) == (item,)
    assert frame.notebook.GetCurrentPage() == frame.mounts
    frame.mounts.table.Select(0)
    app.Yield()
    frame.mounts.table.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() == frame.mounts.table, pformat(
        focus_state(frame.mounts.table)
    )
    ui.enable()
    ui.start()
    assert frame.GetMenuBar().IsEnabled(frame.actions["mount_cancel"])
    pump(
        app,
        lambda: not owner.busy and frame.mounts.observations[item.profile_id].ready,
    )
    assert not errors
    assert frame.mounts.observations[item.profile_id].automatic
    balloon.assert_called_once()
    assert balloon.call_args.args[1] == item.name
    assert balloon.call_args.kwargs["flags"] == wx.ICON_INFORMATION
    process = mounts.processes[item.profile_id]
    original_context, pid = process.context, process.process.pid
    read_on_worker(
        lambda: command(
            config.context(config.repository.active()),
            (
                "config",
                "update",
                "disk",
                "token",
                oauth_token(access_token="renewed-native-canary"),
            ),
            config.cancel,
        )
    )
    owner.submit(ui.observe, ui.observed, "mount", background=True)
    pump(app, lambda: not owner.busy)
    current_observation = frame.mounts.observations[item.profile_id]
    assert current_observation.issue == Issue.NONE and current_observation.automatic
    assert current_observation.pid == pid and current_observation.ready
    assert process.context is original_context
    assert not frame.mounts.attention.text
    assert owner.configuration.current.binding == read_on_worker(
        config.repository.active
    )
    assert not errors
    assert wx.Window.FindFocus() == frame.mounts.table, pformat(
        focus_state(frame.mounts.table)
    )
    ui.details()
    assert details and item.config_id in details[-1]
    assert "Disposable-config-unlock" not in details[-1]
    assert str(mounts.processes[item.profile_id].cache) in details[-1]
    owner.help(wx.CommandEvent())
    assert ("Ctrl+M") in details[-1]
    skipped = []
    ui.key(
        SimpleNamespace(
            GetKeyCode=lambda: wx.WXK_DELETE, Skip=lambda: skipped.append(True)
        )
    )
    assert skipped and not confirmed and mounts.active()
    context_items = []

    def capture(menu):
        context_items.extend(
            (item.GetId(), item.IsEnabled()) for item in menu.GetMenuItems()
        )

    monkeypatch.setattr(frame.mounts.table, "PopupMenu", capture)
    ui.context(wx.ContextMenuEvent())
    expected = {
        "create",
        "stop",
        "remount",
        "open",
        "details",
        "force",
        "disable",
    }
    if current_observation.rc:
        expected.update(("refresh", "vfs"))
        if current_observation.writes.clear:
            expected.add("forget")
    assert context_items == [
        (menu_item.GetId(), menu_item.IsEnabled())
        for menu_item in frame.mount_menu.GetMenuItems()
    ]
    assert {identity for identity, enabled in context_items if enabled} == {
        frame.actions["mount_" + key] for key in expected
    }
    assert wx.Window.FindFocus() == frame.mounts.table, pformat(
        focus_state(frame.mounts.table)
    )
    # Deterministic equivalent of a mount refreshing an OAuth token: real
    # rclone rewrites the same file in its original protection mode.
    frame.remotes.table.Select(
        next(i for i, row in enumerate(frame.remotes.rows) if row.name == "disk")
    )
    previous = frame.remotes.selected()
    read_on_worker(
        lambda: command(
            config.context(config.repository.active()),
            ("config", "update", "disk", "description", "refreshed fixture"),
            config.cancel,
        )
    )
    # The new problem workflow must explain a real rewritten configuration
    # and stop through the existing consent and measured-write safeguards.
    ui.render(
        read_on_worker(lambda: (mounts.profiles(), mounts.supervisor.inspect_all()))
    )
    fault = frame.mounts.observations[item.profile_id]
    assert fault.issue == Issue.CONFIG_CONFLICT
    assert fault.pid and fault.ready
    assert frame.mounts.attention.text
    ui.details()
    assert details[-1].startswith(action_text(fault, owner._))
    MountActions(ui).run("stop")
    pump(
        app,
        lambda: not owner.busy and not mounts.active(),
    )
    assert balloon.call_count == 2
    assert balloon.call_args.args[1] == item.name
    assert balloon.call_args.kwargs["flags"] == wx.ICON_INFORMATION
    assert balloon.call_args.args[0] != balloon.call_args_list[0].args[0]
    current = frame.remotes.selected()
    assert current.remote_id == previous.remote_id
    assert current.revision != previous.revision
    assert current.revision == owner.configuration.current.binding.observation.sha256
    assert wx.Window.FindFocus() == frame.mounts.table, pformat(
        focus_state(frame.mounts.table)
    )
    remote_details = []
    monkeypatch.setattr(
        "btclone.ui.remote_workflows.show_details",
        lambda *args: remote_details.append(args[-1]),
    )
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
    app.Yield()
    frame.remotes.table.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() == frame.remotes.table, pformat(
        focus_state(frame.remotes.table)
    )
    owner.remotes.workflows.details()
    pump(app, lambda: not owner.busy and bool(remote_details))
    assert current.revision in remote_details[-1]
    assert "refreshed fixture" not in remote_details[-1]
    assert "freshest-unrelated-token" not in remote_details[-1]
    assert wx.Window.FindFocus() == frame.remotes.table, pformat(
        focus_state(frame.remotes.table)
    )

    # Updating the GUI must never authorize a previously captured editor.
    def reject_stale() -> Issue:
        with pytest.raises(OperationError) as stale:
            remotes.editor(previous)
        return stale.value.issue

    assert read_on_worker(reject_stale) == Issue.REMOTE_STALE
    assert not errors
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    app.Yield()
    frame.mounts.table.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() == frame.mounts.table, pformat(
        focus_state(frame.mounts.table)
    )
    frame.Iconize(True)
    owner.desktop.mount_action(item.profile_id, "start")
    pump(app, lambda: not owner.busy and mounts.active())
    assert frame.IsIconized()
    assert frame.mounts.observations[item.profile_id].automatic
    read_on_worker(
        lambda: command(
            config.context(config.repository.active()),
            ("config", "update", "disk", "description", "second refresh"),
            config.cancel,
        )
    )
    owner.desktop.mount_action(item.profile_id, "remount")
    pump(app, lambda: not owner.busy and mounts.active())
    assert frame.IsIconized()
    assert frame.remotes.selected().revision != current.revision
    assert (
        frame.remotes.selected().revision
        == mounts.processes[item.profile_id].context.binding.observation.sha256
    )
    assert not errors
    owner.desktop.restore()
    # Closing must ask, keep the UI alive during the worker, then exit only
    # after actual process/filesystem disappearance.
    assert not ui.request_exit()
    assert frame.IsShown() and owner.busy
    pump(app, lambda: owner.closing)
    assert not mounts.active()
    assert confirmed and not errors
