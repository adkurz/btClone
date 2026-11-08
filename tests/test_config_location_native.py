"""Native active-source presentation and safe location actions; no NVDA claim."""

import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import wx
from native_label_helpers import assert_native_label
from native_setup_helpers import click
from test_crypt_remotes_integration import ready
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Issue, Language
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame

pytestmark = pytest.mark.native


@pytest.fixture
def location_ui(app, configs):
    service, root = configs
    resources = []

    def create(view=None):
        preferences = PreferencesService(
            SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
        )
        preferences.select(service.executable.path)
        logger = activity_logger(root / "state")
        frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
        owner = Controller(
            frame, preferences, logger, service.cancel, (), configurations=service
        )
        resources.append((frame, logger))
        frame.Show()
        config = owner.configuration
        config.open()
        config.render(view or ConfigView(None, ConfigState.MISSING))
        app.Yield()
        return owner, config

    yield create
    for frame, logger in resources:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_active_location_all_sources_and_protection_modes(
    app, configs, location_ui, monkeypatch, mode, source
):
    service, _, root = ready(configs, mode, source, monkeypatch)
    view = service.reload()
    path = view.binding.path
    original = Path(path).read_bytes()
    owner, config = location_ui(view)
    assert Path(path).name in owner.frame.GetTitle()
    assert config.view.active_path.GetValue() == path
    assert config.view.active_path.GetWindowStyle() & wx.TE_READONLY
    assert_native_label(config.view.active_path)
    assert config.view.active_path.AcceptsFocusFromKeyboard()
    config.view.active_path.SetFocus()
    pump(app, lambda: wx.Window.FindFocus() == config.view.active_path)
    config.view.active_path.SelectAll()
    config.render(view)
    assert config.view.active_path.GetStringSelection() == path
    assert wx.Window.FindFocus() == config.view.active_path
    assert config.view.active_path.Navigate()
    pump(app, lambda: wx.Window.FindFocus() != config.view.active_path)
    for key in ("copy_path", "open_folder"):
        assert config.view.buttons[key].IsEnabled()

    copied = []
    monkeypatch.setattr(
        wx,
        "TheClipboard",
        SimpleNamespace(
            Open=lambda: True,
            SetData=lambda data: copied.append(data.GetText()) or True,
            Flush=lambda: True,
            Close=lambda: None,
        ),
    )
    click(config.view.buttons["copy_path"])
    assert copied == [path]
    launched = []
    monkeypatch.setattr(
        "os.startfile", lambda *args: launched.append((threading.get_ident(), args))
    )
    gui_thread = threading.get_ident()
    click(config.view.buttons["open_folder"])
    pump(app, lambda: not owner.busy)
    assert launched == [(launched[0][0], (str(Path(path).parent), "explore"))]
    assert launched[0][0] != gui_thread
    assert Path(path).read_bytes() == original
    assert service.repository.active() == view.binding
    selected = owner.selected
    owner.selected = None
    config.enable()
    assert config.view.buttons["copy_path"].IsEnabled()
    assert config.view.buttons["open_folder"].IsEnabled()
    owner.selected = selected

    # Readiness failures retain the adopted source, not the newly discovered one.
    for state in (ConfigState.LOCKED, ConfigState.MISSING, ConfigState.CHANGED):
        config.render(
            replace(view, state=state, discovered_path=str(root / "unaccepted.conf"))
        )
        assert config.view.active_path.GetValue() == path
        assert Path(path).name in owner.frame.GetTitle()
    config.render(ConfigView(None, ConfigState.MISSING))
    assert owner.frame.GetTitle() == "btClone"
    assert not config.view.active_path.GetValue()
    assert not config.view.buttons["copy_path"].IsEnabled()
    assert not config.view.buttons["open_folder"].IsEnabled()


def test_candidates_cancelled_and_failed_selection_preserve_active_location(
    app, configs, location_ui, monkeypatch
):
    service, root = configs
    first, second = root / "accepted ü.conf", root / "candidate.conf"
    write_private(first, b"[local]\ntype = local\nsecret = hidden-value\n")
    write_private(second, b"[candidate]\ntype = local\n")
    preview = service.inspect(first, ConfigSourceMode.EXPLICIT_PATH)
    assert preview.is_preview
    owner, config = location_ui(preview)
    assert owner.frame.GetTitle() == "btClone"
    assert config.view.active_path.GetValue() == ""
    assert not config.view.buttons["copy_path"].IsEnabled()
    owner.submit(
        lambda: service.accept(preview.binding), config.render, "configuration"
    )
    pump(app, lambda: not owner.busy)
    assert not config.current.is_preview
    title = owner.frame.GetTitle()
    monkeypatch.setattr(config, "picker", lambda *args, **kwargs: second)
    monkeypatch.setattr(config, "use_consent", lambda binding: False)
    config.choose()
    pump(app, lambda: not owner.busy)
    assert owner.frame.GetTitle() == title
    assert config.view.active_path.GetValue() == str(first)

    def changed_before_acceptance(binding):
        second.write_bytes(b"[externally-changed]\ntype = local\n")
        return True

    monkeypatch.setattr(config, "use_consent", changed_before_acceptance)
    monkeypatch.setattr("btclone.ui.controller.show_error", lambda *args: None)
    config.choose()
    pump(app, lambda: not owner.busy)
    assert owner.events[-1].issue == Issue.CONFIG_CONFLICT
    assert config.current.state == ConfigState.UNAVAILABLE
    assert owner.frame.GetTitle() == title
    assert config.view.active_path.GetValue() == str(first)
    monkeypatch.setattr(config, "use_consent", lambda binding: True)
    config.choose()
    pump(app, lambda: not owner.busy)
    assert second.name in owner.frame.GetTitle()
    assert config.view.active_path.GetValue() == str(second)
    assert "hidden-value" not in owner.frame.GetTitle()


def test_legacy_adoption_requires_consent_before_claiming_an_active_source(
    app, configs, location_ui, monkeypatch
):
    service, root = configs
    service.private_directory.mkdir()
    legacy = service.private_directory / "rclone.conf"
    write_private(legacy, b"[legacy]\ntype = local\n")
    preview = service.reload(startup=True)
    assert preview.is_preview and service.repository.active() is None
    owner, config = location_ui(preview)
    monkeypatch.setattr("btclone.ui.controller.show_error", lambda *args: None)
    owner.error(Issue.CONFIG_CONFLICT)
    assert config.current.is_preview
    assert owner.frame.GetTitle() == "btClone"
    assert not config.view.active_path.GetValue()
    assert not config.view.buttons["copy_path"].IsEnabled()
    monkeypatch.setattr(config, "use_consent", lambda binding: False)
    click(config.view.recovery)
    assert service.repository.active() is None
    assert config.view.active_path.GetValue() == ""
    monkeypatch.setattr(config, "use_consent", lambda binding: True)
    click(config.view.recovery)
    pump(app, lambda: not owner.busy)
    assert config.view.active_path.GetValue() == str(legacy)
    assert not config.view.recovery.IsShown()


@pytest.mark.parametrize("failure", ["open", "set", "flush"])
def test_clipboard_failures_close_owned_clipboard_and_preserve_focus(
    app, configs, location_ui, monkeypatch, failure
):
    service, root = configs
    path = root / "clipboard.conf"
    write_private(path, b"")
    view = service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    owner, config = location_ui(view)
    calls, errors = [], []
    monkeypatch.setattr(
        wx,
        "TheClipboard",
        SimpleNamespace(
            Open=lambda: failure != "open",
            SetData=lambda data: failure != "set",
            Flush=lambda: failure != "flush",
            Close=lambda: calls.append("close"),
        ),
    )
    original_modal = wx.Dialog.ShowModal

    def dismiss_error(dialog):
        fields = [
            child for child in dialog.GetChildren() if isinstance(child, wx.TextCtrl)
        ]
        assert len(fields) == 2
        assert all(field.GetWindowStyle() & wx.TE_READONLY for field in fields)
        errors.append(dialog.GetTitle())
        wx.CallAfter(dialog.EndModal, wx.ID_OK)
        return original_modal(dialog)

    monkeypatch.setattr(wx.Dialog, "ShowModal", dismiss_error)
    button = config.view.buttons["copy_path"]
    button.SetFocus()
    pump(app, lambda: wx.Window.FindFocus() == button)
    click(button)
    assert calls == ([] if failure == "open" else ["close"])
    assert len(errors) == 1
    pump(app, lambda: wx.Window.FindFocus() == button)
    owner.busy = True
    config.enable()
    config.location.copy_path()
    config.location.open_folder()
    assert len(errors) == 1
    assert not button.IsEnabled()
    owner.busy = False
    config.enable()


def test_open_folder_failure_is_reviewable_without_changing_source(
    app, configs, location_ui, monkeypatch
):
    service, root = configs
    path = root / "folder.conf"
    write_private(path, b"")
    view = service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    owner, config = location_ui(view)
    errors = []
    monkeypatch.setattr(
        "btclone.ui.config_location.show_error", lambda *args: errors.append(args)
    )

    def denied(*args):
        raise OSError("private diagnostic sentinel")

    monkeypatch.setattr("os.startfile", denied)
    click(config.view.buttons["open_folder"])
    pump(app, lambda: not owner.busy)
    assert len(errors) == 1
    assert "private diagnostic sentinel" not in str(errors)
    assert config.view.active_path.GetValue() == str(path)
    assert config.current.state == ConfigState.READY
    assert owner.events[-1].issue == Issue.PATH
