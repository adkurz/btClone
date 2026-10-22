"""Real source/protection matrix for worker delivery, live refresh and safe Exit."""

from itertools import product
from pprint import pformat
from types import SimpleNamespace

import pytest
import wx
from native_focus_helpers import focus_state
from native_mount_helpers import MOUNT_CASES
from native_mount_helpers import native_mount as native_mount
from test_live_configuration import token as oauth_token
from test_native import pump

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.infrastructure.config_runtime import command
from btclone.ui.mount_actions import MountActions
from btclone.ui.mount_form import MountForm
from btclone.ui.mount_guidance import action_text


def test_native_mount_matrix_preserves_source_protection_and_language_pairs():
    """Fail if narrowing the expensive selection loses a required pair."""
    languages = (Language.ENGLISH, Language.GERMAN)
    assert len(MOUNT_CASES) == len(set(product(ConfigSourceMode, ConfigProtectionMode)))
    assert {(source, mode) for source, mode, _ in MOUNT_CASES} == set(
        product(ConfigSourceMode, ConfigProtectionMode)
    )
    assert {(source, language) for source, _, language in MOUNT_CASES} == set(
        product(ConfigSourceMode, languages)
    )
    assert {(mode, language) for _, mode, language in MOUNT_CASES} == set(
        product(ConfigProtectionMode, languages)
    )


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
    backend, root = native_mount.backend, native_mount.root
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
        dialog.fields["target"].ChangeValue(str(root / "mounted"))
        dialog.target_type.SetSelection(2)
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
    assert ("Strg+M" if language == Language.GERMAN else "Ctrl+M") in details[-1]
    skipped = []
    ui.key(
        SimpleNamespace(
            GetKeyCode=lambda: wx.WXK_DELETE, Skip=lambda: skipped.append(True)
        )
    )
    assert skipped and not confirmed and mounts.active()
    context_items = []
    monkeypatch.setattr(
        frame.mounts.table,
        "PopupMenu",
        lambda menu: context_items.extend(item.GetId() for item in menu.GetMenuItems()),
    )
    ui.context(wx.ContextMenuEvent())
    expected = {
        "create",
        "edit",
        "delete",
        "stop",
        "remount",
        "open",
        "details",
        "resolve",
        "force",
        "retry",
        "disable",
    }
    if frame.mounts.observations[item.profile_id].rc:
        expected.add("refresh")
    assert set(context_items) == {frame.actions["mount_" + key] for key in expected}
    assert context_items[0] == frame.actions["mount_stop"]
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
    ui.start()
    pump(app, lambda: not owner.busy and mounts.active())
    assert frame.mounts.observations[item.profile_id].automatic
    read_on_worker(
        lambda: command(
            config.context(config.repository.active()),
            ("config", "update", "disk", "description", "second refresh"),
            config.cancel,
        )
    )
    ui.remount()
    pump(app, lambda: not owner.busy and mounts.active())
    assert frame.remotes.selected().revision != current.revision
    assert (
        frame.remotes.selected().revision
        == mounts.processes[item.profile_id].context.binding.observation.sha256
    )
    assert not errors
    # Closing must ask, keep the UI alive during the worker, then exit only
    # after actual process/filesystem disappearance.
    assert not ui.request_exit()
    assert frame.IsShown() and owner.busy
    pump(app, lambda: owner.closing)
    assert not mounts.active()
    assert confirmed and not errors
