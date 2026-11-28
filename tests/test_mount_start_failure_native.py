"""Exceptional real starts refresh native recovery rows without losing ownership."""

import threading
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import wx
from native_focus_helpers import focus_state
from test_crypt_remotes_integration import ready
from test_native import pump

from btclone.application.mounts import MountService
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import MountProfile, MountState
from btclone.infrastructure.activity import activity_logger, history
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_process import MountProcess
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("failure", ["before_launch", "dead", "live"])
def test_exceptional_start_refreshes_rows_and_releases_cancel(
    configs, monkeypatch, language, mode, failure
):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("disk", "local", {})
    remote = next(item for item in remotes.list() if item.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Start failure fixture",
        str(backend),
        "auto",
    )
    mounts.save(profile)
    store = SqliteSettings(root / "state")
    store.save(replace(store.load(), toggle_window_hotkey="CTRL+SHIFT+ALT+F23"))
    preferences = PreferencesService(store, WindowsDependencies(config.cancel))
    preferences.select(config.executable.path)
    logger = activity_logger(root / "state")
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame,
        preferences,
        logger,
        config.cancel,
        (),
        configurations=config,
        mounts=mounts,
    )
    ui = owner.mounts
    ui.next_poll = float("inf")
    tray = owner.desktop.tray
    assert tray.installed
    balloon = Mock()
    monkeypatch.setattr(tray, "ShowBalloon", balloon)
    errors, children, inspections = [], [], []
    real_start, real_inspect = MountProcess.start, mounts.supervisor.inspect_all
    expected_issue = (
        Issue.MOUNT_START if failure == "before_launch" else Issue.UNEXPECTED
    )

    def start(child, cancel):
        children.append(child)
        if failure == "before_launch":
            raise OperationError(Issue.MOUNT_START)
        real_start(child, cancel)
        (child.cache / "ui-retained-marker").write_bytes(b"Retain this cache")
        if failure == "dead":
            child.process.kill()
            child.process.wait(timeout=3)
        raise OSError("private-start-error-canary")

    def inspected():
        inspections.append(threading.get_ident())
        return real_inspect()

    def error(issue):
        # The state is already released when the normal error presenter runs.
        assert threading.get_ident() == gui_thread
        assert not ui.starting and not ui.loaded and ui.next_poll == 0
        assert ui.view.status.text == issue_text(issue, owner._)
        assert not ui.availability(ui.view.selected())["cancel"]
        assert not ui.availability(ui.view.selected())["edit"]
        assert not ui.availability(ui.view.selected())["delete"]
        errors.append(issue)

    gui_thread = threading.get_ident()
    owner.error = error
    monkeypatch.setattr(MountProcess, "start", start)
    monkeypatch.setattr(mounts.supervisor, "inspect_all", inspected)
    frame.Show()
    app.Yield()
    try:
        owner.start()
        pump(app, lambda: not owner.busy and owner.remotes.ready)
        ui.reload()
        pump(app, lambda: not owner.busy and bool(frame.mounts.rows))
        table = frame.mounts.table
        table.Select(0)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
        # Deliver the notebook's native page transition before assigning focus.
        app.Yield()
        table.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == table, focus_state(table)
        inspections.clear()
        ui.start()
        assert ui.starting
        assert ui.availability(ui.view.selected())["cancel"]
        pump(app, lambda: bool(errors) and ui.loaded and not owner.busy, timeout=20)
        # Even a dead last process gets an automatic idle readback.
        assert errors == [expected_issue] and not ui.starting
        balloon.assert_called_once()
        assert balloon.call_args.kwargs["flags"] == wx.ICON_WARNING
        assert inspections and gui_thread not in inspections
        assert ui.view.selected() == profile
        assert wx.Window.FindFocus() == table, focus_state(table)
        observation = frame.mounts.observations[profile.profile_id]
        previous = mounts.store.previous(profile.profile_id)
        if failure == "before_launch":
            assert not mounts.active() and previous is None
            assert (
                observation.state == MountState.NEEDS_ACTION and observation.pid is None
            )
            assert ui.availability(ui.view.selected())["edit"]
        else:
            assert previous and children[0].cache.is_dir()
            assert (
                children[0].cache / "ui-retained-marker"
            ).read_bytes() == b"Retain this cache"
            assert previous[0] == children[0].target
            assert not ui.availability(ui.view.selected())["edit"]
            assert not ui.availability(ui.view.selected())["delete"]
            if failure == "dead":
                assert not mounts.active() and observation.pid is None
                assert observation.retained and observation.issue == expected_issue
                assert ui.availability(ui.view.selected())["start"]
            else:
                assert mounts.processes[profile.profile_id] is children[0]
                assert (
                    children[0].alive() and observation.pid == children[0].process.pid
                )
                assert ui.availability(ui.view.selected())["stop"]
                assert ui.availability(ui.view.selected())["force"]
        details = []
        monkeypatch.setattr(
            "btclone.ui.mount_controller.show_details",
            lambda *args, **kwargs: details.append(kwargs["technical_details"]),
        )
        ui.details(profile=profile)
        assert len(details) == 1
        # A live child can report a newer RC/readiness fault during readback.
        assert observation.attention_issue.value in details[0]
        assert profile.name not in details[0] and str(backend) not in details[0]
        assert "private-start-error-canary" not in details[0]
        assert any(
            event.code == "error" and event.issue == expected_issue
            for event in owner.events
        )
        pump(app, lambda: tuple(owner.events) == history(root / "state"))
        assert "private-start-error-canary" not in frame.activity_text.GetValue()
        # A later unrelated worker operation must not expose Cancel start.
        ui.next_poll = float("inf")
        release = threading.Event()
        owner.submit(lambda: release.wait(2), lambda result: None, "configuration")
        assert owner.busy and not ui.availability(ui.view.selected())["cancel"]
        release.set()
        pump(app, lambda: not owner.busy)
        assert mounts.store.previous(profile.profile_id) == previous
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)
        owner._dispose()
        app.Yield()
        app.Destroy()
        for handler in logger.handlers:
            handler.close()
