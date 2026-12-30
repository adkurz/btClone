"""Real modal preferences, worker persistence and native keyboard dispatch."""

import threading
import time
from dataclasses import replace

import pytest
import win32con
import wx
from babel.messages.catalog import Catalog
from babel.messages.mofile import write_mo
from native_keyboard_helpers import keyboard_modifiers, post_key
from native_label_helpers import assert_native_label, msaa_name_and_role
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.hotkeys import Hotkey
from btclone.domain.models import Issue, Language, NotificationMode, OperationError
from btclone.domain.remotes import Option
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.activity import history as activity_history
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.hotkey_text import HotkeyText
from btclone.ui.preferences_dialog import PreferencesView

pytestmark = pytest.mark.native


@pytest.fixture
def owner(app, workspace, language):
    cancel = threading.Event()
    store = SqliteSettings(workspace)
    store.save(replace(store.load(), toggle_window_hotkey="CTRL+SHIFT+ALT+F23"))
    service = PreferencesService(store, WindowsDependencies(cancel))
    frame = MainFrame(Translation(language), language)
    logger = activity_logger(workspace)
    controller = Controller(frame, service, logger, cancel, ())
    frame.Show()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
    frame.activity_text.SetFocus()
    app.Yield()
    try:
        yield controller
    finally:
        controller.timer.Stop()
        controller.executor.shutdown(wait=True)
        controller.desktop.tray.dispose()
        frame.Destroy()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


def test_native_additional_catalog_language_survives_preferences_restart(
    app, workspace
):
    store = SqliteSettings(workspace)
    root = workspace / "locale"
    resource = root / "fr_CA/LC_MESSAGES/rclone_options.mo"
    resource.parent.mkdir(parents=True)
    catalog = Catalog(locale="fr_CA", fuzzy=False)
    catalog.add("mode", "Localized fixture", context="option/label")
    with resource.open("wb") as stream:
        write_mo(stream, catalog)

    initial = store.load()

    def choose(view):
        view.language.SetSelection(view.language_codes.index("fr_CA"))
        return view.values()[0]

    selected = inspect_preferences(Translation("en", root), initial, choose)
    store.save(replace(initial, language=selected))

    saved = SqliteSettings(workspace).load()
    assert saved.language == "fr_CA"
    restarted = Translation(saved.language, root)
    assert (
        restarted.remote_metadata("fixture").label(Option("mode", ""))
        == "Localized fixture"
    )
    resource.unlink()
    fallback = Translation(saved.language, root)
    assert fallback.language == "en" and fallback.catalog_failed
    assert (
        inspect_preferences(fallback, saved, lambda view: view.values()[0]) == "fr_CA"
    )


def inspect_preferences(translation, settings, inspect):
    """Inspect controls while the editor still owns its native windows."""
    view = PreferencesView(translation)
    result = []
    failures = []

    def check():
        try:
            result.append(inspect(view))
        except BaseException as error:
            failures.append(error)
        finally:
            view.dialog.EndModal(wx.ID_CANCEL)

    view.show(None, settings, lambda: wx.CallAfter(check))
    if failures:
        raise failures[0]
    return result[0]


def click(button):
    button.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
    )


def change(control, value):
    if isinstance(control, wx.Choice):
        control.SetSelection(value)
        kind = wx.EVT_CHOICE
    else:
        control.SetValue(value)
        kind = wx.EVT_CHECKBOX
    control.GetEventHandler().ProcessEvent(
        wx.CommandEvent(kind.typeId, control.GetId())
    )


def modal(owner, steps, open_dialog=None):
    """Run assertions inside the modal event loop, surfacing failures to pytest."""
    iterator = iter(steps)
    waiting = None
    started = False
    failures = []
    finished = []
    timer = None
    deadline = time.monotonic() + 10

    def advance():
        nonlocal waiting, timer, started
        view = owner.frame.preferences_window
        try:
            if time.monotonic() >= deadline:
                code = getattr(waiting, "__code__", None)
                state = {
                    "waiting_at": (
                        (code.co_filename, code.co_firstlineno) if code else None
                    ),
                    "pending": view.pending if view else None,
                    "busy": owner.busy,
                    "page": view.notebook.GetSelection() if view else None,
                    "appearance": view.appearance.GetSelection() if view else None,
                }
                raise AssertionError(f"Preferences driver timed out: {state}")
            # Opening can itself dispatch messages. A timer tick alone does
            # not prove that ShowModal has made the controls focusable.
            if not started:
                started = (
                    view is not None
                    and view.dialog.IsModal()
                    and view.dialog.IsShownOnScreen()
                )
            if started and (waiting is None or waiting()):
                waiting = next(iterator)
        except StopIteration:
            finished.append(True)
            return
        except BaseException as error:
            failures.append(error)
            if view is not None and view.dialog.IsModal():
                view.dialog.EndModal(wx.ID_CANCEL)
            return
        timer = wx.CallLater(10, advance)

    timer = wx.CallLater(20, advance)
    returned = []

    def open_in_loop():
        (open_dialog or owner.desktop.open_preferences)()
        returned.append(True)

    wx.CallAfter(open_in_loop)
    # Let the modal driver's deadline close its nested loop before the outer
    # pump times out, so a missed native event reports a failure instead of
    # stranding ShowModal after ExitMainLoop.
    try:
        pump(wx.GetApp(), lambda: bool(returned), timeout=12)
        if timer:
            timer.Stop()
        if not finished and not failures:
            advance()
        if failures:
            raise failures[0]
        assert finished, (
            owner.frame.preferences_window,
            owner.busy,
            waiting,
        )
        assert owner.frame.preferences_window is None and not owner.closing
        assert owner.frame.notebook.GetCurrentPage() == owner.frame.activity
    finally:
        if timer:
            timer.Stop()
        # Failed waits leave the generator suspended inside modifier scopes.
        # Restore those scopes now, before another native test can run.
        iterator.close()


def persisted(owner, app):
    results = []
    owner.submit(
        lambda: SqliteSettings(owner.service.store.path.parent).load(),
        results.append,
        "preferences",
    )
    pump(app, lambda: bool(results))
    app.Yield()
    return results[0]


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_default_mount_parent_save_cancel_and_clear(app, owner, workspace, monkeypatch):
    parent = str(workspace)

    class Picker:
        def __init__(self, owner, message, *, defaultPath, style):
            assert defaultPath == ""
            assert style & wx.DD_DIR_MUST_EXIST

        def ShowModal(self):
            return wx.ID_OK

        def GetPath(self):
            return parent

        def Destroy(self):
            pass

    monkeypatch.setattr(wx, "DirDialog", Picker)

    def edit():
        view = owner.frame.preferences_window
        field = view.default_mount_parent
        assert isinstance(field.GetPrevSibling(), wx.StaticText)
        assert not field.GetValue() and not view.changed()
        field.SetValue("relative")
        click(view.ok)
        assert view.notebook.GetCurrentPage() == view.mounts
        assert not view.pending and not owner.service.settings.default_mount_parent
        field.SetValue("")
        click(view.browse_mount_parent)
        assert field.GetValue() == parent and view.ok.IsEnabled()
        click(view.ok)
        assert view.pending and not field.IsEnabled()
        yield lambda: owner.frame.preferences_window is None

    modal(owner, edit())
    assert persisted(owner, app).default_mount_parent == parent

    def discard():
        view = owner.frame.preferences_window
        assert view.default_mount_parent.GetValue() == parent
        view.default_mount_parent.SetValue("")
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, discard())
    assert persisted(owner, app).default_mount_parent == parent

    def clear():
        view = owner.frame.preferences_window
        field = view.default_mount_parent
        assert field.GetValue() == parent
        view.notebook.SetSelection(view.notebook.FindPage(view.mounts))
        field.SetValue("")
        assert view.ok.IsEnabled()
        click(view.ok)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, clear())
    assert persisted(owner, app).default_mount_parent == ""


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_successful_preferences_save_survives_activity_failure(app, owner, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from btclone.ui.messages import issue_text

    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    real_info = owner.logger.info
    worker_ids = []

    def unavailable(message):
        worker_ids.append(threading.get_ident())
        raise PermissionError("private-log-canary")

    monkeypatch.setattr(owner.logger, "info", unavailable)
    errors = MagicMock()
    monkeypatch.setattr(owner, "error", errors)
    save = MagicMock(wraps=owner.service.desktop)
    monkeypatch.setattr(owner.service, "desktop", save)
    shortcut = "CTRL+SHIFT+ALT+F22"

    def edit():
        view = owner.frame.preferences_window
        change(view.close_to_tray, True)
        view.hotkey.text.SetValue(shortcut)
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, edit())
    save.assert_called_once()
    errors.assert_not_called()
    assert owner.service.settings.close_to_tray
    assert owner.service.settings.toggle_window_hotkey == shortcut
    assert owner.desktop.hotkey.binding.active[1] == Hotkey.parse(shortcut)
    saved = persisted(owner, app)
    assert saved == owner.service.settings
    assert owner.activity_issue == Issue.ACTIVITY_STORAGE
    warning = issue_text(Issue.ACTIVITY_STORAGE, owner._)
    assert warning in owner.frame.activity_text.GetValue()
    assert not owner.frame.activity_text.IsEditable()
    owner.desktop.reload_activity()
    pump(app, lambda: not owner.busy)
    assert warning in owner.frame.activity_text.GetValue()
    assert any(event.code == "preferences" for event in owner.events)
    assert "private-log-canary" not in owner.frame.activity_text.GetValue()
    monkeypatch.setattr(owner.logger, "info", real_info)
    clock[0] = 5
    pump(app, lambda: not owner.busy and owner.activity_issue == Issue.NONE)
    assert activity_history(owner.service.store.path.parent) == tuple(owner.events)
    assert warning not in owner.frame.activity_text.GetValue()
    assert owner.desktop.hotkey.binding.active[1] == Hotkey.parse(shortcut)
    assert worker_ids and threading.get_ident() not in worker_ids
    save.assert_called_once()
    errors.assert_not_called()


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_editor_uses_the_stock_general_page_only(app, owner, monkeypatch):
    """Check page kinds before wx takes ownership and renders the real tabs."""
    add_page = wx.PreferencesEditor.AddPage
    kinds = []

    def register(editor, page):
        kinds.append(
            page.GetKind() if isinstance(page, wx.StockPreferencesPage) else None
        )
        return add_page(editor, page)

    monkeypatch.setattr(wx.PreferencesEditor, "AddPage", register)

    def inspect():
        view = owner.frame.preferences_window
        assert kinds == [wx.StockPreferencesPage.Kind_General, None, None, None, None]
        assert view.notebook.GetCurrentPage() == view.language.GetParent()
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, inspect())


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_initial_tab_notification_targets_general_only_while_current(
    owner, monkeypatch
):
    # Test the MSAA child ID independently of desktop focus and NVDA speech.
    events = []
    monkeypatch.setattr(wx.Accessible, "NotifyEvent", lambda *args: events.append(args))
    monkeypatch.setattr(wx.Notebook, "HasFocus", lambda self: True)

    def inspect():
        view = owner.frame.preferences_window
        book = view.notebook
        yield lambda: bool(events)
        assert events == [(wx.ACC_EVENT_OBJECT_FOCUS, book, wx.OBJID_CLIENT, 1)]
        events.clear()
        book.SetSelection(1)
        view._announce_initial_tab()
        book.SetSelection(0)
        monkeypatch.setattr(wx.Notebook, "HasFocus", lambda self: False)
        view._announce_initial_tab()
        assert not events
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, inspect())


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_preferences_expose_named_property_pages_and_native_controls(app, owner):
    # Windows SDK oleacc.h roles differ numerically from wx.AccRole.
    property_page, combo_box, grouping, text = 0x26, 0x2E, 0x14, 0x2A

    def inspect():
        view = owner.frame.preferences_window
        controls = (
            (view.language, combo_box),
            (view.appearance, grouping),
            (view.default_mount_parent, text),
            (view.jobs, combo_box),
            (view.hotkey.text, text),
        )
        assert view.notebook.GetPageCount() == len(controls)
        for index, (control, role) in enumerate(controls):
            view.notebook.SetSelection(index)
            page = view.notebook.GetCurrentPage()
            caption = view.notebook.GetPageText(index)
            assert control.GetParent() == page and control.IsShownOnScreen()
            assert caption and msaa_name_and_role(page) == (caption, property_page)
            label = control if role == grouping else assert_native_label(control)
            assert msaa_name_and_role(control) == (label.GetLabelText(), role)
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, inspect())


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_preferences_pages_keyboard_drafts_and_recording(app, owner, language):
    saved_hotkey = "CTRL+SHIFT+ALT+F21"
    initial = owner.service.settings

    def edit():
        view = owner.frame.preferences_window
        expected = [
            view.panel,
            view.design,
            view.mounts,
            view.transfers,
            view.shortcuts,
        ]
        assert [
            view.notebook.GetPage(i) for i in range(view.notebook.GetPageCount())
        ] == expected
        assert view.notebook.GetCurrentPage() == view.panel
        assert not view.hotkey.text.IsShownOnScreen()
        with keyboard_modifiers():
            post_key(view.notebook, win32con.VK_RIGHT)
            yield lambda: view.notebook.GetCurrentPage() == view.design
            post_key(view.notebook, win32con.VK_LEFT)
            yield lambda: view.notebook.GetCurrentPage() == view.panel
        assert not view.changed()
        change(view.close_to_tray, True)
        view.notebook.SetSelection(view.notebook.FindPage(view.mounts))
        view.default_mount_parent.SetFocus()
        with keyboard_modifiers((win32con.VK_CONTROL,)):
            post_key(view.default_mount_parent, win32con.VK_TAB)
            yield lambda: view.notebook.GetCurrentPage() == view.transfers
            assert view.jobs.IsShownOnScreen()
            view.jobs.SetFocus()
            post_key(view.jobs, win32con.VK_TAB)
            yield lambda: view.notebook.GetCurrentPage() == view.shortcuts
        assert view.hotkey.text.IsShownOnScreen()
        children = list(view.shortcuts.GetChildren())
        assert isinstance(children[children.index(view.hotkey.text) - 1], wx.StaticText)
        view.hotkey.text.SetValue(saved_hotkey)
        click(view.hotkey.record)
        assert view.hotkey.recording
        # Pointer or programmatic tab selection must also end hidden capture.
        view.notebook.SetSelection(0)
        assert not view.hotkey.recording
        assert view.hotkey.text.GetValue() == saved_hotkey
        assert view.close_to_tray.GetValue()
        click(view.ok)
        assert view.pending and view.status.IsShownOnScreen()
        yield lambda: owner.frame.preferences_window is None

    modal(owner, edit())
    saved = persisted(owner, app)
    assert saved.toggle_window_hotkey == saved_hotkey and saved.close_to_tray
    assert saved.language == initial.language

    def reopen():
        view = owner.frame.preferences_window
        assert view.notebook.GetCurrentPage() == view.panel
        view.show_shortcuts()
        assert view.hotkey.text.GetValue() == HotkeyText(
            owner.frame.translation.gettext
        ).format(Hotkey.parse(saved_hotkey))
        assert view.close_to_tray.GetValue()
        view.hotkey.text.SetValue("CTRL+SHIFT+ALT+F20")
        change(view.close_to_tray, False)
        assert view.notebook.GetCurrentPage() == view.shortcuts
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, reopen())
    assert persisted(owner, app) == saved

    def restore():
        view = owner.frame.preferences_window
        assert view.notebook.GetCurrentPage() == view.panel
        view.show_shortcuts()
        view.hotkey.text.SetValue(initial.toggle_window_hotkey)
        click(view.ok)
        assert view.notebook.GetCurrentPage() == view.shortcuts
        assert view.pending and view.status.IsShownOnScreen()
        yield lambda: owner.frame.preferences_window is None

    modal(owner, restore())
    assert persisted(owner, app).toggle_window_hotkey == initial.toggle_window_hotkey


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_ok_cancel_reopen_and_preferences_persistence(app, owner):
    initial = owner.service.settings
    assert owner.frame.notebook.GetPageCount() == 7
    assert owner.frame.preferences_window is None
    menu_bar = owner.frame.GetMenuBar()
    tools = next(
        menu_bar.GetMenu(i)
        for i in range(menu_bar.GetMenuCount())
        if menu_bar.GetMenu(i).FindItemById(owner.frame.actions["preferences"])
    )
    item = tools.FindItemById(owner.frame.actions["preferences"])
    assert item.GetItemLabel().endswith("...\tCtrl+,")

    original_shortcut_display = HotkeyText(owner._).format(
        Hotkey.parse(initial.toggle_window_hotkey)
    )

    def edit():
        view = owner.frame.preferences_window
        assert view.dialog.IsModal()
        assert owner.frame.notebook.FindPage(view.dialog) == wx.NOT_FOUND
        assert view.dialog.HasFlag(wx.RESIZE_BORDER)
        assert view.notebook.GetParent() == view.dialog
        assert view.ok == view.dialog.FindWindow(wx.ID_OK)
        assert view.cancel == view.dialog.FindWindow(wx.ID_CANCEL)
        owner.desktop.open_preferences()
        assert owner.frame.preferences_window is view
        assert {
            child.GetId()
            for child in view.dialog.GetChildren()
            if isinstance(child, wx.Button)
        } == {wx.ID_OK, wx.ID_CANCEL}
        assert view.hotkey.text.GetValue() == original_shortcut_display
        children = list(view.panel.GetChildren())
        assert isinstance(children[children.index(view.language) - 1], wx.StaticText)
        notification_label = children[children.index(view.notifications) - 1]
        assert (
            isinstance(notification_label, wx.StaticText)
            and notification_label.GetLabel()
        )
        assert view.language.GetSelection() == view.language_codes.index(
            initial.language
        )
        assert not view.changed()
        change(view.language, view.language_codes.index(Language.GERMAN))
        change(view.close_to_tray, True)
        change(view.notifications, list(NotificationMode).index(NotificationMode.ALL))
        assert view.ok.IsEnabled()
        click(view.ok)
        assert view.pending and not view.cancel.IsEnabled()
        yield lambda: owner.frame.preferences_window is None

    def menu():
        owner.frame.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.EVT_MENU.typeId, owner.frame.actions["preferences"])
        )

    modal(owner, edit(), menu)
    saved = persisted(owner, app)
    assert saved == owner.service.settings
    assert saved.language == Language.GERMAN and saved.close_to_tray
    assert saved.notifications == NotificationMode.ALL

    def discard():
        view = owner.frame.preferences_window
        # The saved language applies on restart, including shortcut key names.
        assert view.hotkey.text.GetValue() == original_shortcut_display
        change(view.language, view.language_codes.index(Language.ENGLISH))
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, discard())
    assert persisted(owner, app) == saved

    def reopen():
        view = owner.frame.preferences_window
        assert view.language.GetSelection() == view.language_codes.index(saved.language)
        assert view.close_to_tray.GetValue()
        assert (
            list(NotificationMode)[view.notifications.GetSelection()]
            == saved.notifications
        )
        change(view.close_to_tray, False)
        click(view.ok)
        yield lambda: not view.pending
        assert owner.frame.preferences_window is None

    modal(owner, reopen())
    saved = persisted(owner, app)
    assert not saved.close_to_tray
    assert saved.language == Language.GERMAN


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("dismiss", ["escape", "close", "cancel", "enter"])
def test_shortcut_and_unsaved_dismissal(app, owner, dismiss):
    initial = owner.service.settings
    opened = []

    def edit():
        view = owner.frame.preferences_window
        assert view.dialog.IsModal()
        opened.append(True)
        with keyboard_modifiers():
            if dismiss != "enter":
                change(view.language, view.language_codes.index(Language.GERMAN))
                change(view.close_to_tray, True)
            if dismiss == "escape":
                post_key(view.language, win32con.VK_ESCAPE)
            elif dismiss == "enter":
                post_key(view.language, win32con.VK_RETURN)
            elif dismiss == "close":
                view.dialog.Close()
            else:
                click(view.cancel)
            yield lambda: owner.frame.preferences_window is None

    def shortcut():
        activity = owner.frame.activity_text
        activity.SetFocus()
        app.Yield()
        with keyboard_modifiers((win32con.VK_CONTROL,)):
            post_key(activity, 0xBC)
            pump(app, lambda: opened and owner.frame.preferences_window is None)

    modal(owner, edit(), shortcut)
    assert persisted(owner, app) == initial


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_editor_default_button_validates_before_saving(app, owner):
    """Enter must not let the stock dialog close over an invalid draft."""
    initial = owner.service.settings

    def edit():
        view = owner.frame.preferences_window
        view.bandwidth.SetValue("-1")
        with keyboard_modifiers():
            post_key(view.language, win32con.VK_RETURN)
            yield lambda: view.notebook.GetCurrentPage() == view.transfers
            assert view.dialog.IsModal() and not view.pending
            assert owner.service.settings == initial
            view.bandwidth.SetValue("2500")
            post_key(view.bandwidth, win32con.VK_RETURN)
            yield lambda: owner.frame.preferences_window is None

    modal(owner, edit())
    assert persisted(owner, app).transfer_limits.bandwidth == 2500


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_save_failure_keeps_draft_and_supports_retry(app, owner, monkeypatch):
    store = owner.service.store
    original_save = store.save
    errors, threads = [], []

    def fail(settings):
        threads.append(threading.get_ident())
        raise OperationError(Issue.CONFIG_ACCESS)

    monkeypatch.setattr(store, "save", fail)
    monkeypatch.setattr(
        "btclone.ui.controller.show_error", lambda *args: errors.append(args)
    )

    def edit():
        view = owner.frame.preferences_window
        change(view.language, view.language_codes.index(Language.GERMAN))
        change(view.close_to_tray, True)
        click(view.ok)
        yield lambda: not view.pending
        assert view.dialog.IsModal() and view.ok.IsEnabled()
        assert view.language.GetSelection() == view.language_codes.index(
            Language.GERMAN
        )
        assert (
            view.close_to_tray.GetValue() and not owner.service.settings.close_to_tray
        )
        assert errors and errors[0][0] == view.dialog
        assert threads and all(t != threading.get_ident() for t in threads)
        monkeypatch.setattr(store, "save", original_save)
        click(view.ok)
        yield lambda: not view.pending

    modal(owner, edit())
    saved = persisted(owner, app)
    assert saved.close_to_tray and saved.language == Language.GERMAN


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_pending_save_rejects_close_and_escape(app, owner, monkeypatch):
    original_save = owner.service.store.save
    entered, release = threading.Event(), threading.Event()

    def held_save(settings):
        entered.set()
        assert release.wait(5)
        return original_save(settings)

    monkeypatch.setattr(owner.service.store, "save", held_save)

    def edit():
        view = owner.frame.preferences_window
        change(view.close_to_tray, True)
        click(view.ok)
        yield entered.is_set
        assert view.pending and not view.dialog.Close()
        assert not view.ok.IsEnabled() and not view.cancel.IsEnabled()
        assert not view.language.IsEnabled()
        with keyboard_modifiers():
            post_key(view.dialog, win32con.VK_ESCAPE)
            yield lambda: True
        assert view.dialog.IsModal() and view.pending
        release.set()
        yield lambda: not view.pending

    try:
        modal(owner, edit())
    finally:
        release.set()
    assert persisted(owner, app).close_to_tray


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("background", [False, True])
def test_save_waits_for_existing_worker(app, owner, background):
    entered, release = threading.Event(), threading.Event()

    def held_work():
        entered.set()
        assert release.wait(5)

    owner.submit(held_work, lambda result: None, "preferences", background=background)

    def edit():
        view = owner.frame.preferences_window
        assert entered.is_set()
        change(view.close_to_tray, True)
        assert view.ok.IsEnabled() == background
        click(view.ok)
        assert view.pending == background
        assert not owner.service.settings.close_to_tray
        release.set()
        if not background:
            yield lambda: not owner.busy
            assert view.ok.IsEnabled()
            click(view.ok)
        yield lambda: not view.pending

    try:
        modal(owner, edit())
    finally:
        release.set()
    assert persisted(owner, app).close_to_tray


@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_transfer_limits_draft_validation_save_and_cancel(app, owner, language):
    from btclone.domain.models import TransferLimits

    def edit():
        view = owner.frame.preferences_window
        for field in (view.jobs, view.bandwidth):
            assert isinstance(field.GetPrevSibling(), wx.StaticText)
        assert view.read_limits() == TransferLimits()
        view.jobs.SetSelection(2)
        view.bandwidth.SetValue("-1")
        click(view.ok)
        assert view.notebook.GetCurrentPage() == view.transfers
        assert (
            not view.pending
            and owner.service.settings.transfer_limits == TransferLimits()
        )
        view.bandwidth.SetValue("1450000")
        click(view.ok)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, edit())
    assert persisted(owner, app).transfer_limits == TransferLimits(3, 1450000)

    def discard():
        view = owner.frame.preferences_window
        assert view.read_limits() == TransferLimits(3, 1450000)
        view.bandwidth.SetValue("100")
        click(view.cancel)
        yield lambda: owner.frame.preferences_window is None

    modal(owner, discard())
    assert persisted(owner, app).transfer_limits == TransferLimits(3, 1450000)
