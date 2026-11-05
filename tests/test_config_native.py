"""Actual wx labels, worker delivery and focus in English; no NVDA claim."""

import threading
from pathlib import Path

import pytest
import wx
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Language, State
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_operations import ConfigurationOperations
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_source_create_export_protection_and_recovery_actions(
    app, configs, monkeypatch, language
):
    service, root = configs
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    preferences.select(service.executable.path)
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(language), language)
    controller = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    errors = []
    controller.error = errors.append
    config = controller.configuration
    frame.Show()
    config.open()
    counter = []

    def modal(dialog):
        if dialog.GetTitle() == frame.translation.gettext("New configuration password"):
            counter.append(len(counter) + 1)
            value = f"Config-native-flow-{counter[-1]}-strong!"
            children = list(dialog.GetChildren())
            passwords = [
                control for control in children if isinstance(control, wx.TextCtrl)
            ]
            assert len(passwords) == 2
            for control in passwords:
                assert control.GetWindowStyle() & wx.TE_PASSWORD
                assert isinstance(children[children.index(control) - 1], wx.StaticText)
                control.ChangeValue(value)
        return wx.ID_OK

    # Only native user choices are injected; every service/Windows/rclone adapter
    # and the normal worker/delivery/diagnostic path remain production code.
    monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
    monkeypatch.setattr(wx.SingleChoiceDialog, "ShowModal", modal)
    monkeypatch.setattr(config, "use_consent", lambda binding: True)
    monkeypatch.setattr(config, "shared_confirmation", lambda caption: True)
    monkeypatch.setattr(config, "plaintext_consent", lambda: True)
    monkeypatch.setattr(
        config,
        "mode_choice",
        lambda current=None: current or ConfigProtectionMode.PLAINTEXT,
    )
    monkeypatch.setattr("btclone.ui.config_operations.show_details", lambda *args: None)

    def completed():
        pump(app, lambda: not controller.busy, timeout=20)
        assert errors == []

    try:
        source = root / "gui-original.conf"
        original = b"[local]\ntype = local\nsecret = never-show-in-ui\n"
        write_private(source, original)
        monkeypatch.setattr(config, "picker", lambda *args, **kwargs: source)
        config.choose()
        completed()
        assert config.current.binding.path == str(source)
        config.create()
        completed()
        assert config.current.binding.source == ConfigSourceMode.MANAGED_PRIVATE
        assert source.read_bytes() == original
        operations = ConfigurationOperations(config)
        destination = root / "gui-export.conf"
        monkeypatch.setattr(config, "picker", lambda *args, **kwargs: destination)
        operations.export()
        completed()
        assert destination.exists()
        operations.encrypt()
        completed()
        first = config.current.binding.credential
        assert (
            config.current.binding.observation.protection
            == ConfigProtectionMode.ENCRYPTED
        )
        operations.rotate()
        completed()
        assert config.current.binding.credential != first
        operations.decrypt()
        completed()
        assert config.current.binding.credential is None
        backup = next(
            item
            for item in service.repository.backups()
            if item.binding.credential == first
        )
        monkeypatch.setattr(
            operations.backup_actions, "choose_backup", lambda *args: backup
        )
        operations.backup_actions.restore_choices((backup,))
        completed()
        assert config.current.binding.credential == first
        Path(config.current.binding.path).unlink()
        config.reload()
        completed()
        assert config.current.state == ConfigState.MISSING
        operations.backup_actions.restore_choices((backup,))
        completed()
        assert config.current.state == ConfigState.READY
        assert "Config-native-flow" not in config.view.details.GetValue()
        app.Yield()
        size = config.view.GetClientSize()
        bitmap = wx.Bitmap(size.width, size.height)
        memory = wx.MemoryDC(bitmap)
        memory.Blit(0, 0, size.width, size.height, wx.ClientDC(config.view), 0, 0)
        memory.SelectObject(wx.NullBitmap)
        evidence = (
            Path(__file__).resolve().parents[1]
            / "target"
            / f"config-ui-{language.value}.png"
        )
        assert bitmap.SaveFile(str(evidence), wx.BITMAP_TYPE_PNG)
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("setup", ["fresh", "saved_rclone", "ready", "missing"])
def test_startup_opens_configuration_only_without_an_active_binding(
    app, configs, monkeypatch, setup
):
    service, root = configs
    executable = service.executable.path
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda _: ()
    )
    monkeypatch.setenv("PATH", str(Path(executable).parent))
    if setup != "fresh":
        preferences.select(executable)
    if setup in {"ready", "missing"}:
        source = root / "startup.conf"
        write_private(source, b"[local]\ntype = local\n")
        service.accept(service.inspect(source, ConfigSourceMode.EXPLICIT_PATH).binding)
        if setup == "missing":
            source.unlink()
    original = service.repository.active()

    logger = activity_logger(root / "state")
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, preferences, logger, service.cancel, (), service)
    config = owner.configuration
    frame.Show()
    try:
        owner.start()
        pump(app, lambda: not owner.busy)
        if setup == "fresh":
            assert owner.view.IsShown() and not config.view.IsShown()
            assert preferences.settings.selected is None
            button = owner.view.buttons["select"]
            assert button.IsEnabled()
            event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
            button.GetEventHandler().ProcessEvent(event)
            pump(app, lambda: not owner.busy)

        assert owner.selected.state == State.READY
        assert not owner.view.IsShown()
        assert service.repository.active() == original
        assert config.view.IsShown() is (original is None)
        if original is None:
            assert wx.Window.FindFocus() == config.view.buttons["default"]
            assert config.view.buttons["choose"].IsEnabled()
            config.view.Close()
            owner.open_installations()
            owner.refresh()
            pump(app, lambda: not owner.busy)
            assert owner.view.IsShown() and not config.view.IsShown()
        else:
            expected = ConfigState.READY if setup == "ready" else ConfigState.MISSING
            assert config.current.state == expected
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_configuration_worker_labels_focus_and_localization(
    app, configs, monkeypatch, language
):
    service, root = configs
    cancel = service.cancel
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(cancel)
    )
    preferences.select(service.executable.path)
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(language), language)
    controller = Controller(
        frame, preferences, logger, cancel, (), configurations=service
    )
    errors = []
    controller.error = errors.append
    frame.Show()
    config = controller.configuration
    config.open()
    try:
        app.Yield()
        assert wx.Window.FindFocus() == config.view.details
        assert config.view.GetTitle() == ("Configuration")
        for control in (config.view.details, config.view.remotes):
            children = list(config.view.GetChildren())
            assert isinstance(children[children.index(control) - 1], wx.StaticText)
        source = root / "native config ü.conf"
        write_private(
            source, b"[local]\ntype = local\nsecret = never-show-option-values\n"
        )
        focus = wx.Window.FindFocus()
        thread_ids = []

        def work():
            thread_ids.append(threading.get_ident())
            return service.accept(
                service.inspect(source, ConfigSourceMode.EXPLICIT_PATH).binding
            )

        controller.submit(work, config.render, "configuration")
        pump(app, lambda: not controller.busy)
        assert errors == []
        assert thread_ids[0] != threading.get_ident()
        assert config.current.state == ConfigState.READY
        assert config.view.remotes.GetItemCount() == 1
        assert config.view.status.text in frame.overview_text.GetValue()
        assert "never-show-option-values" not in frame.overview_text.GetValue()
        assert "never-show-option-values" not in config.view.details.GetValue()
        assert wx.Window.FindFocus() == focus
        assert str(source) in config.view.details.GetValue()
        assert config.view.buttons["reload"].IsEnabled()
        assert config.view.details.GetWindowStyle() & wx.TE_READONLY
        confirmations = []
        monkeypatch.setattr(
            config,
            "shared_confirmation",
            lambda caption: confirmations.append(caption) or False,
        )
        binding = service.repository.active()
        definitions = service.definitions(service.verified_active())
        ConfigurationOperations(config).save()
        pump(app, lambda: not controller.busy)
        assert not confirmations and errors == []
        assert service.repository.active().config_id == binding.config_id
        assert service.repository.active().path == str(source)
        assert service.definitions(service.verified_active()) == definitions
        assert service.repository.backups() and not service.repository.pending()
        assert wx.Window.FindFocus() == focus
        config.view.details.SelectAll()
        assert (
            config.view.details.GetStringSelection() == config.view.details.GetValue()
        )
        config.view.buttons["choose"].SetFocus()
        assert config.view.Close()
        app.Yield()
        assert not config.view.IsShown()
        config.open()
        app.Yield()
        assert wx.Window.FindFocus() == config.view.details
        assert str(source) in config.view.details.GetValue()
        config.view.remotes.SetFocus()
        controller.submit(service.reload, config.render, "configuration")
        pump(app, lambda: not controller.busy)
        assert errors == []
        assert wx.Window.FindFocus() == config.view.remotes
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
