"""Temporary unavailability hides stale rows without losing same-source selection."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import wx

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    Observation,
)
from btclone.domain.models import Language
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame
from btclone.ui.remote_controller import RemoteController

pytestmark = pytest.mark.native


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("transition", ["recover", "switch", "removed", "unknown"])
def test_remote_selection_recovery_restores_only_a_matching_identity(
    workspace, language, transition
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=False,
        closing=False,
        mounts=SimpleNamespace(render_current=MagicMock()),
    )
    controller = RemoteController(owner, SimpleNamespace())
    path = str(workspace / "config.conf")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(workspace),
        Observation(
            path, path, "0" * 64, "original", ConfigProtectionMode.PLAINTEXT, True, True
        ),
    )
    remote = Remote(binding.config_id, str(uuid4()), "0" * 64, "fixture", "local")
    first = replace(remote, remote_id=str(uuid4()), name="first")
    controller.configuration_changed(
        ConfigView(binding, ConfigState.READY, remote_rows=(first, remote))
    )
    frame.remotes.table.Select(1)
    frame.remotes.table.Focus(1)
    frame.Show()
    app.Yield()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
    app.Yield()
    frame.mounts.table.SetFocus()
    app.Yield()
    try:
        assert wx.Window.FindFocus() == frame.mounts.table
        controller.configuration_changed(ConfigView(binding, ConfigState.CHANGED))
        app.Yield()
        assert not frame.remotes.rows and not controller.ready
        assert all(
            not frame.GetMenuBar().IsEnabled(frame.actions[key])
            for key in controller.handlers
        )
        assert wx.Window.FindFocus() == frame.mounts.table
        if transition == "unknown":
            controller.configuration_changed(ConfigView(None, ConfigState.UNAVAILABLE))
        if transition == "switch":
            binding = replace(binding, config_id=str(uuid4()))
            remote = replace(remote, config_id=binding.config_id)
            first = replace(first, config_id=binding.config_id)
        elif transition == "removed":
            remote = replace(remote, remote_id=str(uuid4()))
        refreshed = replace(remote, revision="1" * 64)
        first = replace(first, revision=refreshed.revision)
        controller.configuration_changed(
            ConfigView(binding, ConfigState.READY, remote_rows=(first, refreshed))
        )
        app.Yield()
        assert frame.remotes.selected() == (
            refreshed if transition == "recover" else None
        )
        assert frame.remotes.table.GetFocusedItem() == (
            1 if transition == "recover" else 0
        )
        assert controller.unavailable_selection is None
        assert wx.Window.FindFocus() == frame.mounts.table
    finally:
        frame.Destroy()
        app.Yield()
        app.Destroy()
