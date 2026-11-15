"""Actual wx labels, worker delivery and focus in English; no NVDA claim."""

import threading
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
import win32con
import wx
from native_focus_helpers import focus_state
from native_keyboard_helpers import after_native_messages, keyboard_modifiers, post_key
from test_crypt_remotes_integration import external_remote_change, ready
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Assessment, Issue, Language, OperationError, State
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_files import digest, write_private
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.config_dialog import ConfigurationDialog
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


def click(button):
    assert button.IsEnabled() and button.IsShown()
    event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
    button.GetEventHandler().ProcessEvent(event)


@pytest.mark.native
@pytest.mark.parametrize("has_active_path", [False, True])
def test_configuration_escape_restores_focus(app, has_active_path):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    dialog = ConfigurationDialog(frame, frame.translation)
    opener = frame.remotes.table
    target = dialog.buttons["source"]
    if has_active_path:
        dialog.active_path.ChangeValue(r"C:\fixture\rclone.conf")
        target = dialog.active_path

    try:
        frame.Show()
        app.Yield()
        opener.SetFocus()
        assert wx.Window.FindFocus() == opener, focus_state(opener)
        dialog.open()
        app.Yield()
        assert wx.Window.FindFocus() == target, focus_state(target)

        dispatched = []
        with keyboard_modifiers():
            post_key(target, win32con.VK_ESCAPE)
            after_native_messages(lambda: dispatched.append(True))
            pump(app, lambda: bool(dispatched))
        assert not dialog.IsShown()
        assert wx.Window.FindFocus() == opener, focus_state(opener)
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
def test_configuration_entry_opens_installations_without_selected_rclone(app, configs):
    service, root = configs
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    frame.Show()
    try:
        action = frame.remotes.configuration_action
        action.SetFocus()
        click(action)
        app.Yield()
        assert frame.installation_window.IsShown()
        assert not owner.configuration.view.IsShown()
        frame.installation_window.Close()
        app.Yield()
        assert wx.Window.FindFocus() == action
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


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
    choose_backup = None
    other_backup = None

    def modal(dialog):
        if dialog.GetTitle() == frame.translation.gettext("Configuration backups"):
            choices = next(
                child for child in dialog.GetChildren() if isinstance(child, wx.ListBox)
            )
            assert choose_backup is not None and other_backup is not None
            backups = service.repository.backups()
            restore = dialog.FindWindow(wx.ID_REVERT)
            for item, allowed in ((other_backup, False), (choose_backup, True)):
                choices.SetSelection(backups.index(item))
                event = wx.CommandEvent(wx.EVT_LISTBOX.typeId, choices.GetId())
                choices.GetEventHandler().ProcessEvent(event)
                assert restore.IsEnabled() is allowed
            return wx.ID_REVERT
        if dialog.GetTitle() == config.view.buttons[
            "source"
        ].GetLabelText().removesuffix("..."):
            dialog.SetSelection(1)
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
    monkeypatch.setattr(config, "shared_confirmation", lambda *args, **kwargs: True)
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
        click(config.view.buttons["source"])
        completed()
        assert config.current.binding.path == str(source)
        assert not config.view.recovery.IsShown()
        operations = config.operations
        operations.backup()
        completed()
        (other_backup,) = service.repository.backups()
        config.create()
        completed()
        assert config.current.binding.source == ConfigSourceMode.MANAGED_PRIVATE
        assert source.read_bytes() == original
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
        choose_backup = next(
            item
            for item in service.repository.backups()
            if item.binding.credential == first
        )
        click(config.view.buttons["backups"])
        completed()
        assert config.current.binding.credential == first
        Path(config.current.binding.path).unlink()
        config.reload()
        completed()
        assert config.current.state == ConfigState.MISSING
        click(config.view.recovery)
        completed()
        assert config.current.state == ConfigState.READY
        assert not config.view.recovery.IsShown()
        assert "Config-native-flow" not in config.view.details_text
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
@pytest.mark.parametrize(
    "setup",
    [
        "fresh",
        "saved_rclone",
        "ready",
        "empty",
        "missing",
        "changed_plaintext",
        "changed_encrypted",
        "reload_error",
        "rclone_missing",
        "discovery_error",
    ],
)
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
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.current_search_path",
        lambda: str(Path(executable).parent),
    )
    if setup != "fresh":
        preferences.select(executable)
    changed = setup in {"changed_plaintext", "changed_encrypted"}
    if changed:
        mode, source_mode = (
            (ConfigProtectionMode.PLAINTEXT, ConfigSourceMode.RCLONE_DEFAULT)
            if setup == "changed_plaintext"
            else (ConfigProtectionMode.ENCRYPTED, ConfigSourceMode.EXPLICIT_PATH)
        )
        service, remotes, _ = ready(configs, mode, source_mode, monkeypatch)
        changed_bytes = external_remote_change(
            remotes, "create", "new-local", {}, type="local"
        )
    elif setup in {"ready", "empty", "missing", "reload_error"}:
        source = root / "startup.conf"
        write_private(source, b"" if setup == "empty" else b"[local]\ntype = local\n")
        service.accept(service.inspect(source, ConfigSourceMode.EXPLICIT_PATH).binding)
        if setup == "missing":
            source.unlink()
    original = service.repository.active()

    def fail(**kwargs):
        raise OperationError(Issue.UNEXPECTED)

    if setup == "reload_error":
        monkeypatch.setattr(service, "reload", fail)
    if setup == "discovery_error":
        monkeypatch.setattr(preferences, "discover", fail)
    if setup == "rclone_missing":
        monkeypatch.setattr(
            WindowsDependencies,
            "rclone",
            lambda self, path: Assessment(State.MISSING, path=path),
        )

    logger = activity_logger(root / "state")
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, preferences, logger, service.cancel, (), service)
    config = owner.configuration
    errors = []
    owner.error = errors.append
    table = frame.remotes.table
    focused_rows = []

    def record_row_focus(event):
        focused_rows.append(table.GetItemText(event.GetIndex()))
        event.Skip()

    def assert_status_row(message):
        assert table.GetItemCount() == 1
        assert table.GetItemText(0) == message
        assert table.GetFirstSelected() == table.GetFocusedItem() == 0
        assert frame.remotes.selected() is None
        assert not frame.remotes.buttons["details"].IsEnabled()

    try:
        assert not frame.IsShown()
        assert_status_row("Loading remotes ...")
        frame.Show()
        app.Yield()
        assert wx.Window.FindFocus() == table, focus_state(table)
        assert_status_row("Loading remotes ...")
        table.Bind(wx.EVT_LIST_ITEM_FOCUSED, record_row_focus)
        owner.start()
        pump(app, lambda: not owner.busy)
        if setup in {"rclone_missing", "discovery_error"}:
            assert not config.view.IsShown()
            assert owner.view.IsShown() == (setup == "rclone_missing")
            assert errors == ([Issue.UNEXPECTED] if setup == "discovery_error" else [])
            assert_status_row("Could not load remotes.")
            return
        if setup == "fresh":
            assert owner.view.IsShown() and not config.view.IsShown()
            assert preferences.settings.selected is None
            button = owner.view.buttons["select"]
            assert not button.IsEnabled()
            row = next(
                i
                for i, candidate in enumerate(owner.candidates)
                if candidate.path.casefold() == executable.casefold()
            )
            owner.view.rclone_list.Select(row)
            app.Yield()
            click(button)
            pump(app, lambda: not owner.busy)

        assert owner.selected.state == State.READY
        assert not owner.view.IsShown()
        active = service.repository.active()
        if changed:
            assert replace(active, observation=original.observation) == original
            assert active.observation.sha256 == digest(changed_bytes)
            assert active.observation.target == original.observation.target
            assert active.observation.protection == original.observation.protection
        else:
            assert active == original
        assert config.view.IsShown() is (original is None)
        if original is None:
            assert_status_row("No active configuration")
            assert wx.Window.FindFocus() == config.view.buttons["source"]
            assert config.view.buttons["source"].IsEnabled()
            config.view.Close()
            owner.open_installations()
            click(owner.view.buttons["refresh"])
            pump(app, lambda: not owner.busy)
            assert owner.view.IsShown() and not config.view.IsShown()
        else:
            expected = {
                "ready": ConfigState.READY,
                "empty": ConfigState.READY,
                "missing": ConfigState.MISSING,
                "changed_plaintext": ConfigState.READY,
                "changed_encrypted": ConfigState.READY,
                "reload_error": ConfigState.MISSING,
            }[setup]
            assert config.current.state == expected
            assert wx.Window.FindFocus() == table, focus_state(table)
            if setup == "ready":
                assert table.GetItemCount() == 1
                assert table.GetItemText(0) == "local"
                assert table.GetFocusedItem() == table.GetFirstSelected() == 0
                assert frame.remotes.selected().name == "local"
                assert focused_rows[-1] == "local"
                reload_config = Mock(wraps=service.reload)
                monkeypatch.setattr(service, "reload", reload_config)
                with keyboard_modifiers():
                    post_key(table, win32con.VK_F5)
                    pump(app, lambda: reload_config.called and not owner.busy)
                reload_config.assert_called_once_with()
                config.open()
                app.Yield()
                reload_button = config.view.buttons["reload"]
                reload_button.SetFocus()
                reload_config.reset_mock()
                with keyboard_modifiers((win32con.VK_CONTROL,)):
                    post_key(reload_button, ord("R"))
                    pump(app, lambda: reload_config.called and not owner.busy)
                reload_config.assert_called_once_with()
                config.view.Close()
            elif setup == "empty":
                assert table.GetItemCount() == 0
            elif changed:
                assert config.current.binding == active
                assert {remote.name for remote in frame.remotes.rows} == {
                    "unrelated",
                    "new-local",
                }
                assert Path(original.path).read_bytes() == changed_bytes
            else:
                assert_status_row("Could not load remotes.")
                assert focused_rows[-1] == "Could not load remotes."
                focused_rows.clear()
                frame.remotes.show_load_error()
                app.Yield()
                assert not focused_rows
        assert errors == ([Issue.UNEXPECTED] if setup == "reload_error" else [])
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
        assert wx.Window.FindFocus() == config.view.buttons["source"]
        assert config.view.GetTitle() == "Configuration"
        children = list(config.view.GetChildren())
        assert isinstance(
            children[children.index(config.view.active_path) - 1], wx.StaticText
        )
        source = root / "native config ü.conf"
        write_private(source, b"[local]\ntype=local\nsecret=never-show-option-values\n")
        config.view.active_path.SetFocus()
        assert wx.Window.FindFocus() == config.view.active_path
        focus = config.view.active_path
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
        assert config.view.status.text in frame.overview_text.GetValue()
        assert "never-show-option-values" not in frame.overview_text.GetValue()
        assert "never-show-option-values" not in config.view.details_text
        assert wx.Window.FindFocus() == focus
        assert str(source) == config.view.active_path.GetValue()
        assert config.view.buttons["reload"].IsEnabled()
        assert config.view.active_path.GetWindowStyle() & wx.TE_READONLY
        confirmations = []
        monkeypatch.setattr(
            config,
            "shared_confirmation",
            lambda caption: confirmations.append(caption) or False,
        )
        binding = service.repository.active()
        backups = service.repository.backups()
        definitions = service.definitions(service.verified_active())
        config.operations.save()
        pump(app, lambda: not controller.busy)
        assert not confirmations and errors == []
        rewritten = service.repository.active()
        assert replace(rewritten, observation=binding.observation) == binding
        assert rewritten.observation.sha256 != binding.observation.sha256
        assert rewritten.observation.sha256 == digest(source.read_bytes())
        assert rewritten.observation.protection == binding.observation.protection
        assert config.current.binding == rewritten
        assert service.definitions(service.verified_active()) == definitions
        assert service.repository.backups() == backups
        assert service.repository.pending() is None
        assert wx.Window.FindFocus() == focus

        def inspect_details(dialog):
            text = next(
                child
                for child in dialog.GetChildren()
                if isinstance(child, wx.TextCtrl)
            )
            assert text.GetWindowStyle() & wx.TE_READONLY
            text.SelectAll()
            assert text.GetStringSelection() == config.view.details_text
            return wx.ID_OK

        monkeypatch.setattr(wx.Dialog, "ShowModal", inspect_details)
        click(config.view.buttons["details"])
        config.view.buttons["source"].SetFocus()
        assert config.view.Close()
        app.Yield()
        assert not config.view.IsShown()
        config.open()
        app.Yield()
        assert wx.Window.FindFocus() == config.view.active_path
        assert str(source) == config.view.active_path.GetValue()
        config.view.active_path.SetFocus()
        controller.submit(service.reload, config.render, "configuration")
        pump(app, lambda: not controller.busy)
        assert errors == []
        assert wx.Window.FindFocus() == config.view.active_path
        config.render(ConfigView(config.current.binding, ConfigState.CHANGED))
        assert config.view.recovery.IsShown()
        monkeypatch.setattr(config, "use_consent", lambda binding: False)
        click(config.view.recovery)
        pump(app, lambda: not controller.busy)
        assert config.current.state == ConfigState.CHANGED
        assert service.repository.active().config_id == binding.config_id
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
