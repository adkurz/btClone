"""Real native forms, menu/worker workflows and redaction, with injected user choices."""

import threading
from collections.abc import Callable
from pathlib import Path

import pytest
import win32con
import wx
from native_context_helpers import context_command
from native_focus_helpers import focus_state
from native_keyboard_helpers import after_native_messages, keyboard_modifiers, post_key
from test_native import pump

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.domain.remotes import (
    ConnectionState,
    Option,
    Provider,
    RemoteEditor,
)
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text
from btclone.ui.provider_picker import ProviderPicker
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_name_dialog import RemoteNameDialog
from btclone.ui.remote_text import connection_status, connection_text


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_native_real_remote_workflows(app, configs, monkeypatch, language, mode):
    service, root = configs
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Remote-native-unlock-test-ä!"
        if mode == ConfigProtectionMode.ENCRYPTED
        else None,
    )
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    preferences.select(service.executable.path)
    # Deliver native messages left pending by synchronous fixture preparation.
    app.Yield()
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    remote_controller, panel = owner.remotes, frame.remotes
    errors, diagnostics, test_results = [], [], []
    show_operation_error = owner.error
    owner.error = errors.append
    frame.Show()
    app.Yield()
    frame.notebook.SetSelection(0)
    monkeypatch.setattr(
        owner.configuration,
        "shared_confirmation",
        lambda caption: pytest.fail("Remote action repeated configuration consent"),
    )
    monkeypatch.setattr(
        "btclone.ui.remote_workflows.confirmation",
        lambda *args: pytest.fail("Ordinary remote action requested confirmation"),
    )
    monkeypatch.setattr(
        "btclone.ui.remote_workflows.show_details",
        lambda *args, **kwargs: diagnostics.append(args[-1]),
    )

    def result_dialog(*args, **kwargs):
        assert threading.get_ident() == gui_thread
        test_results.append(args)
        diagnostics.append(args[-1])

    monkeypatch.setattr("btclone.ui.remote_controller.show_details", result_dialog)

    def choose_local(dialog):
        dialog.search.SetValue("local")
        dialog.providers.SetSelection(
            next(
                i
                for i, provider in enumerate(dialog.matches)
                if provider.name == "local"
            )
        )
        return wx.ID_OK

    monkeypatch.setattr(ProviderPicker, "ShowModal", choose_local)

    show_name = RemoteNameDialog.ShowModal

    def enter_new_name(dialog):
        name = "native-created"
        if name in dialog.existing:
            name = "native-cancelled"
        dialog.entry.SetValue(name)
        wx.CallAfter(dialog.accept, wx.CommandEvent())
        return show_name(dialog)

    monkeypatch.setattr(RemoteNameDialog, "ShowModal", enter_new_name)

    def enter_name(dialog):
        if dialog.GetTitle() == frame.translation.gettext("Rename remote"):
            assert dialog.GetValue() == panel.selected().name
            text = next(
                child
                for child in dialog.GetChildren()
                if isinstance(child, wx.TextCtrl)
            )
            assert text.IsEditable()
            text.SetSelection(-1, -1)
            text.WriteText("native-renamed")
            assert text.GetValue() == "native-renamed"
            # The injected modal response must transfer the native edit value
            # just as the dialog's real OK handler does.
            assert dialog.TransferDataFromWindow()
            assert dialog.GetValue() == "native-renamed"
        else:
            if dialog.GetTitle() == frame.translation.gettext("Duplicate remote"):
                assert dialog.GetValue() == ""
            dialog.SetValue(
                str(root)
                if dialog.GetTitle()
                == frame.translation.gettext("Read-only remote test")
                else "native-copy"
            )
        return wx.ID_OK

    monkeypatch.setattr(wx.TextEntryDialog, "ShowModal", enter_name)

    show_modal = RemoteForm.ShowModal

    def change_boolean(form):
        assert threading.get_ident() == gui_thread
        assert form.name == "native-created"
        assert form.step == 0
        option = form.inputs["nounc", ""]
        assert isinstance(option.control, wx.CheckBox)
        assert option.control.GetValue() == (form.editor.remote is not None)
        option.control.SetValue(form.editor.remote is None)
        form.validate(wx.CommandEvent())
        assert form.step == 2
        assert form.parameters == {"nounc": "false" if form.editor.remote else "true"}
        for input_ in form.inputs.values():
            control = input_.control
            if isinstance(control, wx.CheckBox):
                assert control.GetLabel()
            else:
                children = list(control.GetParent().GetChildren())
                assert isinstance(children[children.index(control) - 1], wx.StaticText)
            assert isinstance(input_.details, wx.Button)
        deadline = wx.CallLater(60000, form.EndModal, wx.ID_CANCEL)
        try:
            result = show_modal(form)
        finally:
            deadline.Stop()
        assert result == wx.ID_OK
        return result

    monkeypatch.setattr(RemoteForm, "ShowModal", change_boolean)
    completed_forms = 0
    workflow_form = remote_controller.workflows.form

    def finished_form(editor: RemoteEditor, **kwargs) -> None:
        nonlocal completed_forms
        workflow_form(editor, **kwargs)
        completed_forms += 1

    monkeypatch.setattr(remote_controller.workflows, "form", finished_form)
    gui_thread = threading.get_ident()
    routes = []
    route_threads = []
    original_call = ConfigController.call

    def counted_call(rc, route, values):
        assert threading.get_ident() != gui_thread, "RC I/O blocked the GUI thread"
        routes.append(route)
        route_threads.append(threading.get_ident())
        return original_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", counted_call)
    reload_events = []
    reload_service = service.reload

    def counted_reload():
        reload_events.append(threading.get_ident())
        return reload_service()

    monkeypatch.setattr(service, "reload", counted_reload)
    monkeypatch.setattr(
        remote_controller.service,
        "list",
        lambda: pytest.fail(
            "The UI must use the rows from its fresh configuration result"
        ),
    )

    def completed(after_forms=0):
        # Worker idleness can precede the modal result and its readback.
        pump(
            app,
            lambda: (
                not owner.busy
                and (bool(errors) or completed_forms >= after_forms)
                and not any(
                    isinstance(window, RemoteForm) and window.IsShown()
                    for window in wx.GetTopLevelWindows()
                )
            ),
            timeout=60,
        )
        assert not errors

    def read_on_worker[T](work: Callable[[], T]) -> T:
        """Keep real fixture readbacks on the same worker as production actions."""
        found: list[T] = []
        owner.submit(work, found.append, "configuration")
        completed()
        assert len(found) == 1
        return found[0]

    def menu(key):
        first = len(route_threads)
        # The worker becomes idle before CallAfter opens the setup form. Wait
        # for that workflow to return, including modal disposal and readback.
        after_forms = completed_forms + int(
            key in {"remote_create", "remote_edit"} and remote_controller.allowed(key)
        )
        if key == "remote_create":
            frame.ProcessWindowEvent(
                wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions[key])
            )
        else:
            context_command(monkeypatch, panel.table, remote_controller.captions[key])
        completed(after_forms)
        assert all(thread != gui_thread for thread in route_threads[first:])

    def rename_with_f2():
        event = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
        event.SetKeyCode(wx.WXK_F2)
        panel.table.SetFocus()
        app.Yield()
        panel.table.GetEventHandler().ProcessEvent(event)
        completed()

    def select(name):
        current = panel.table.GetFirstSelected()
        if current >= 0:
            panel.table.Select(current, False)
        row = next(i for i, remote in enumerate(panel.rows) if remote.name == name)
        panel.table.Select(row)
        panel.table.Focus(row)
        panel.table.SetFocus()
        app.Yield()
        remote_controller.enable()

    try:
        providers = read_on_worker(
            lambda: remote_controller.service.registry(service.verified_active())
        )
        routes.clear()
        route_threads.clear()
        assert set(panel.buttons) == {"create", "details"}
        owner.configuration.render(
            read_on_worker(
                lambda: service.inspect(
                    Path(service.repository.active().path),
                    ConfigSourceMode.MANAGED_PRIVATE,
                )
            )
        )
        assert not remote_controller.ready and not owner.busy
        owner.configuration.reload()
        completed()
        assert routes == ["core/version", "config/dump"]
        assert all(thread != gui_thread for thread in route_threads)
        assert panel.rows == () and remote_controller.allowed("remote_create")
        assert {
            child
            for child in panel.GetChildren()
            if isinstance(child, wx.Button) and child.IsShown()
        } == set(panel.buttons.values())
        reload_events.clear()
        menu("remote_create")
        assert panel.selected().name == "native-created"
        assert len(reload_events) == 1
        select("native-created")
        initial = panel.selected().remote_id
        with monkeypatch.context() as addition:
            before = read_on_worker(
                lambda: Path(service.repository.active().path).read_bytes()
            )
            offered = []

            def cancel_provider(dialog):
                offered.append(dialog.GetTitle())
                return wx.ID_CANCEL

            def add_from_context(window, context_menu):
                item = next(
                    item
                    for item in context_menu.GetMenuItems()
                    if item.GetItemLabel()
                    == remote_controller.captions["remote_create"]
                )
                assert item.IsEnabled()
                assert context_menu.ProcessEvent(
                    wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId())
                )

            addition.setattr(ProviderPicker, "ShowModal", cancel_provider)
            addition.setattr(wx.Window, "PopupMenu", add_from_context)
            remote_controller.context(wx.ContextMenuEvent())
            completed()
            assert offered == [owner._("Choose remote type")]
            assert panel.selected().remote_id == initial
            assert wx.Window.FindFocus() == panel.table, focus_state(panel.table)
            assert (
                read_on_worker(
                    lambda: Path(service.repository.active().path).read_bytes()
                )
                == before
            )
        reload_events.clear()
        menu("remote_edit")
        assert panel.selected().remote_id == initial
        assert owner.configuration.current.remote_rows == panel.rows
        assert (
            owner.configuration.current.binding.observation.sha256
            == panel.selected().revision
        )
        assert len(reload_events) == 1
        select("native-created")
        assert (
            read_on_worker(lambda: service.definitions(service.verified_active()))[
                "native-created"
            ]["nounc"]
            == "false"
        )
        menu("remote_test")
        assert panel.tests[initial].state == "success"
        assert len(test_results) == 1
        assert test_results[-1][1] == owner._("Remote test result")
        assert "native-created" in test_results[-1][2]
        assert connection_text(ConnectionState.SUCCESS, owner._) in test_results[-1][2]
        assert panel.table.GetItemText(0, 2) == connection_status(
            ConnectionState.SUCCESS, owner._
        )
        assert wx.Window.FindFocus() == panel.table, focus_state(panel.table)
        with monkeypatch.context() as missing_path:
            missing_path.setattr(
                wx.TextEntryDialog, "GetValue", lambda dialog: str(root / "missing")
            )
            menu("remote_test")
        assert panel.tests[initial].state == ConnectionState.PATH
        assert len(test_results) == 2
        assert connection_text(ConnectionState.PATH, owner._) in test_results[-1][2]
        assert panel.table.GetItemText(0, 2) == connection_status(
            ConnectionState.PATH, owner._
        )
        assert wx.Window.FindFocus() == panel.table, focus_state(panel.table)
        menu("remote_details")
        assert "nounc = " in diagnostics[-1] and "false" not in diagnostics[-1]

        def cancel_name(dialog):
            enter_name(dialog)
            return wx.ID_CANCEL

        for action in ("remote_duplicate", "remote_rename"):
            with monkeypatch.context() as cancelled:
                cancelled.setattr(wx.TextEntryDialog, "ShowModal", cancel_name)
                before = read_on_worker(
                    lambda: Path(service.repository.active().path).read_bytes()
                )
                first = len(routes)
                if action == "remote_rename":
                    rename_with_f2()
                else:
                    menu(action)
                assert len(routes) == first
                assert (
                    read_on_worker(
                        lambda: Path(service.repository.active().path).read_bytes()
                    )
                    == before
                )
                assert panel.selected().remote_id == initial
        menu("remote_duplicate")
        assert panel.selected().name == "native-copy"
        assert panel.selected().remote_id != initial
        select("native-created")
        with monkeypatch.context() as collision:
            dialogs = []

            def use_occupied_name(dialog):
                dialog.SetValue("native-copy")
                return wx.ID_OK

            def dismiss_error(parent, title, message, diagnostic, details_label):
                dialogs.append((message, diagnostic))

            collision.setattr(wx.TextEntryDialog, "ShowModal", use_occupied_name)
            collision.setattr(owner, "error", show_operation_error)
            collision.setattr("btclone.ui.controller.show_error", dismiss_error)
            rename_with_f2()
            issue = Issue.REMOTE_NAME_EXISTS
            assert dialogs == [
                (
                    issue_text(issue, owner._),
                    owner._("Safe diagnostic code: %(code)s") % {"code": issue.value},
                )
            ]
            assert panel.selected().remote_id == initial
            assert {row.name for row in panel.rows} == {"native-created", "native-copy"}
            assert wx.Window.FindFocus() == panel.table, focus_state(panel.table)
        rename_with_f2()
        assert panel.selected().remote_id == initial
        select("native-renamed")
        assert panel.selected().remote_id == initial
        menus = []
        refresh_from_context = False
        reloads = []
        original_reload = service.reload

        def reload_configuration():
            reloads.append(threading.get_ident())
            return original_reload()

        monkeypatch.setattr(service, "reload", reload_configuration)

        def popup(window, menu):
            menus.append(
                tuple(
                    (i.GetItemLabelText(), i.IsEnabled()) for i in menu.GetMenuItems()
                )
            )
            if refresh_from_context:
                refresh = next(
                    item
                    for item in menu.GetMenuItems()
                    if item.GetItemLabel()
                    == remote_controller.captions["remote_refresh"]
                )
                assert refresh.IsEnabled()
                menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, refresh.GetId()))

        monkeypatch.setattr(wx.Window, "PopupMenu", popup)
        remote_controller.context(wx.ContextMenuEvent())
        remote_controller.context()
        assert menus[0] == menus[1]
        create = frame.new_menu.FindItemById(frame.actions["remote_create"])
        assert create.IsEnabled() and menus[0][0][1]
        refresh_from_context = True
        panel.table.Select(panel.table.GetFirstSelected(), False)
        remote_controller.context(
            wx.ContextMenuEvent(pos=panel.table.ClientToScreen(wx.Point(-1, -1)))
        )
        assert sum(enabled for _, enabled in menus[-1]) == 2
        completed()
        assert len(reloads) == 1 and reloads[0] != gui_thread
        assert wx.Window.FindFocus() == panel.table, focus_state(panel.table)
        assert {remote.name for remote in panel.rows} == {
            "native-renamed",
            "native-copy",
        }
        assert len(test_results) == 2
        refresh_from_context = False
        menu("remote_refresh")
        assert len(reloads) == 2 and all(thread != gui_thread for thread in reloads)
        select("native-renamed")
        with monkeypatch.context() as deletion:
            confirmations = []
            accepted = False

            def confirm_delete(parent, caption, message):
                confirmations.append((caption, message))
                return accepted

            deletion.setattr("btclone.ui.remote_workflows.confirmation", confirm_delete)
            before = read_on_worker(
                lambda: Path(service.repository.active().path).read_bytes()
            )
            first = len(routes)
            menu("remote_delete")
            assert (
                read_on_worker(
                    lambda: Path(service.repository.active().path).read_bytes()
                )
                == before
            )
            assert len(routes) == first
            assert panel.selected().remote_id == initial
            accepted = True
            menu("remote_delete")
            assert len(confirmations) == 2
            assert all(
                caption == owner._("Remove remote definition")
                and "native-renamed" in message
                for caption, message in confirmations
            )
        assert all(r.name != "native-renamed" for r in panel.rows)
        select("native-copy")
        backend = next(p for p in providers if p.name == "sftp")
        form = RemoteForm(panel, RemoteEditor(None, backend, {}), owner._)
        try:
            for field in ("pass", "key_file_pass", "key_pem"):
                assert form.inputs[field, ""].control.GetWindowStyle() & wx.TE_PASSWORD
                assert form.inputs[field, ""].control.GetValue() == ""
        finally:
            form.dispose()
        assert panel.table.GetWindowStyle() & wx.LC_REPORT
        assert "native-copy" in {r.name for r in panel.rows}
        with monkeypatch.context() as choices:
            offered = []

            def choose_crypt(dialog):
                dialog.search.SetValue("crypt")
                dialog.providers.SetSelection(
                    next(
                        i
                        for i, provider in enumerate(dialog.matches)
                        if provider.name == "crypt"
                    )
                )
                return wx.ID_OK

            choices.setattr(ProviderPicker, "ShowModal", choose_crypt)
            choices.setattr(
                remote_controller.workflows,
                "form",
                lambda editor, **kwargs: offered.append(editor),
            )
            remote_controller.workflows.create()
            pump(app, lambda: not owner.busy and bool(offered), timeout=45)
            assert not errors
            assert (
                offered[0].provider.name == "crypt" and offered[0].targets == panel.rows
            )
            errors.clear()
        remote_controller.writable = False
        remote_controller.enable()
        for action in (
            "remote_edit",
            "remote_create",
            "remote_duplicate",
            "remote_rename",
            "remote_delete",
        ):
            assert not remote_controller.allowed(action)
        for action in ("remote_details", "remote_test", "remote_refresh"):
            assert remote_controller.allowed(action)
        remote_controller.context()
        assert not create.IsEnabled() and not menus[-1][0][1]
        owner.busy = True
        remote_controller.enable()
        remote_controller.context()
        assert not any(enabled for _, enabled in menus[-1])
        owner.busy = False
        remote_controller.enable()
        menu("remote_create")
        assert {r.name for r in panel.rows} == {"native-copy"}
        opened_documents = []
        monkeypatch.setattr(frame, "_open_document", opened_documents.append)
        panel.table.SetFocus()
        app.Yield()
        assert wx.Window.FindFocus() == panel.table, focus_state(panel.table)
        dispatched = []
        with keyboard_modifiers():
            post_key(panel.table, win32con.VK_F1)
            after_native_messages(lambda: dispatched.append(True))
            pump(app, lambda: bool(dispatched))
        assert opened_documents == ["manual"], focus_state(panel.table)
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


@pytest.mark.native
@pytest.mark.parametrize("exclusive", [False, True])
def test_native_variant_fields_follow_provider_choice(app, exclusive):
    frame = wx.Frame(None)
    provider = Provider(
        "fixture",
        "Fixture",
        (
            Option(
                "provider",
                "",
                default="first",
                exclusive=exclusive,
                examples=(("first", "First"), ("second", "Second")),
            ),
            Option("value", "", provider="first"),
            Option("value", "", kind="int", provider="second"),
        ),
    )
    form = RemoteForm(frame, RemoteEditor(None, provider, {}), lambda text: text)
    try:
        assert form.holders["value", "first"].IsShown()
        assert not form.holders["value", "second"].IsShown()
        field = form.inputs["provider", ""]
        choice = field.control if exclusive else field.suggestions
        assert isinstance(choice, wx.Choice)
        assert choice.GetString(0).endswith(f"({field.option.default})")
        assert field.choices[0] == ""
        choice.SetSelection(2)
        event = wx.CommandEvent(wx.EVT_CHOICE.typeId, choice.GetId())
        event.SetInt(2)
        choice.GetEventHandler().ProcessEvent(event)
        assert not form.holders["value", "first"].IsShown()
        assert form.holders["value", "second"].IsShown()
        form.inputs["value", "first"].control.ChangeValue("hidden-value")
        form.inputs["value", "second"].control.ChangeValue("42")
        form.collect()
        assert form.parameters == {"provider": "second", "value": "42"}
    finally:
        form.dispose()
        frame.Destroy()
        app.Yield()
