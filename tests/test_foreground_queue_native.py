"""Real worker/native delivery preserves queued saves and exposes saturation."""

import threading
from types import SimpleNamespace

import pytest
import wx
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.transfers import TransferDefaults
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.live_region import announce_text
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import MAX_PENDING_ACTIONS, Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text
from btclone.ui.mount_controller import MountController
from btclone.ui.remote_controller import RemoteController
from btclone.ui.transfer_controller import TransferController


@pytest.fixture
def queued_owner(app, workspace, language):
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    frame.Show()
    app.Yield()
    frame.activity_text.SetFocus()
    app.Yield()
    yield owner
    pump(app, lambda: not owner.busy)
    frame.Close()
    app.Yield()
    for handler in logger.handlers:
        handler.close()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "action", ["remote_create", "mount_create", "transfer_create", "transfer_temporary"]
)
@pytest.mark.parametrize("queued", [False, True])
@pytest.mark.parametrize("load_fails", [False, True])
def test_new_dialog_preparation_acknowledges_once(
    app, queued_owner, monkeypatch, action, queued, load_fails
):
    owner = queued_owner
    frame = owner.frame
    status = frame.dialog_preparation
    entered, release = threading.Event(), threading.Event()
    loading, finish = threading.Event(), threading.Event()
    scheduled_start = threading.Event()
    opened, errors, loads, announcements = [], [], [], []

    def announce(hwnd, text):
        announce_text(hwnd, text)
        announcements.append((hwnd, text))

    monkeypatch.setattr("btclone.infrastructure.live_region.announce_text", announce)

    def background():
        entered.set()
        assert release.wait(5)

    def load():
        loads.append(action)
        loading.set()
        assert finish.wait(5)
        if load_fails:
            raise OperationError(Issue.CONFIG_LOCKED)
        return ()

    def opened_dialog(*args):
        assert not status.IsShown()
        opened.append(action)

    def failed(issue):
        assert not status.IsShown()
        errors.append(issue)

    owner.error = failed
    owner.remotes = RemoteController(owner, SimpleNamespace(catalog=load))
    owner.remotes.ready = owner.remotes.writable = True
    if action == "mount_create":
        owner.mounts = MountController(
            owner,
            SimpleNamespace(
                processes={},
                remotes=SimpleNamespace(list=load),
                take_configuration_view=lambda: None,
                launch_pending=lambda: False,
                active=lambda: False,
            ),
        )
        owner.mounts.loaded = True
        owner.mounts.next_poll = float("inf")
        monkeypatch.setattr("btclone.ui.mount_controller.show_details", opened_dialog)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        focus = frame.summary_details
    elif action == "remote_create":
        monkeypatch.setattr(owner.remotes.workflows, "choose_name", opened_dialog)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
        focus = frame.remotes.buttons["create"]
    else:
        config_id = "test-config"
        temporary = action == "transfer_temporary"

        def defaults(requested_id, *, include_bisync):
            assert requested_id == config_id
            assert include_bisync is not temporary
            load()
            return TransferDefaults(0, 4, 8, -1, False)

        def show_form(*args, temporary):
            assert temporary == (action == "transfer_temporary")
            opened_dialog()

        owner.configuration = SimpleNamespace(
            current=SimpleNamespace(binding=SimpleNamespace(config_id=config_id)),
            enable=lambda: None,
        )
        owner.transfers = TransferController(
            owner,
            SimpleNamespace(
                active=scheduled_start.is_set,
                defaults=defaults,
                take_configuration_view=lambda: None,
            ),
        )
        owner.transfers.loaded = True
        owner.transfers.next_poll = float("inf")
        monkeypatch.setattr(owner.transfers, "show_form", show_form)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        focus = frame.summary_details
    owner._enable(True)
    focus.SetFocus()
    app.Yield()
    assert wx.Window.FindFocus() == focus

    def request():
        assert frame.ProcessEvent(
            wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions[action])
        )

    try:
        if queued:
            owner.submit(background, lambda _: None, "discovery", background=True)
            pump(app, entered.is_set)
        assert frame.GetMenuBar().IsEnabled(frame.actions[action])
        request()
        request()
        assert status.IsShownOnScreen()
        assert announcements == [(status.GetHandle(), status.GetLabelText())]
        assert frame.dialog_preparing(action)
        assert wx.Window.FindFocus() == focus
        if queued:
            assert len(owner.after_background) == 1 and not loading.is_set()
            release.set()
        pump(app, loading.is_set)
        assert status.IsShownOnScreen()
        request()
        assert wx.Window.FindFocus() == focus
        finish.set()
        pump(app, lambda: bool(opened or errors) and not owner.busy)
        assert loads == [action] and not owner.after_background
        assert opened == ([] if load_fails else [action])
        assert errors == ([Issue.CONFIG_LOCKED] if load_fails else [])
        assert frame.GetMenuBar().IsEnabled(frame.actions[action])
        assert not status.IsShown() and not frame.dialog_preparing(action)
        assert wx.Window.FindFocus() == focus
        assert len(announcements) == 1
        if queued and not load_fails and owner.transfers:
            entered.clear()
            release.clear()

            def start_on_worker():
                background()
                scheduled_start.set()

            owner.submit(start_on_worker, lambda _: None, "transfer", background=True)
            pump(app, entered.is_set)
            request()
            assert frame.dialog_preparing(action)
            release.set()
            pump(app, lambda: bool(errors) and not owner.busy)
            assert errors == [Issue.TRANSFER_BUSY]
            assert loads == [action] and opened == [action]
            assert not status.IsShown() and not frame.dialog_preparing(action)
    finally:
        release.set()
        finish.set()
        scheduled_start.clear()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("first_fails", [False, True])
def test_queued_real_settings_saves_finish_in_order(
    app, queued_owner, monkeypatch, first_fails
):
    owner = queued_owner
    gui_thread = threading.get_ident()
    entered, release = threading.Event(), threading.Event()
    calls, completed, failed, errors = [], [], [], []
    monkeypatch.setattr(owner, "error", errors.append)
    focus = wx.Window.FindFocus()

    def background():
        entered.set()
        assert release.wait(5)

    def save(number):
        assert threading.get_ident() != gui_thread
        calls.append(number)
        if first_fails and number == 0:
            raise OperationError(Issue.STATE_STORAGE)
        owner.service.language(Language.GERMAN if number % 2 == 0 else Language.ENGLISH)
        return number

    def delivered(number):
        assert threading.get_ident() == gui_thread
        completed.append(number)

    try:
        owner.submit(background, lambda _: None, "discovery", background=True)
        pump(app, entered.is_set)
        for number in range(3):
            owner.submit(
                lambda n=number: save(n), delivered, "selection", failed=failed.append
            )
        assert len(owner.after_background) == 3
        release.set()
        pump(app, lambda: len(completed) + len(failed) == 3 and not owner.busy)
        assert calls == [0, 1, 2]
        assert completed == ([1, 2] if first_fails else [0, 1, 2])
        assert failed == errors == ([Issue.STATE_STORAGE] if first_fails else [])
        assert owner.service.store.load().language == Language.GERMAN
        assert not owner.after_background
        assert wx.Window.FindFocus() == focus
    finally:
        release.set()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_queue_full_error_is_selectable_and_accepted_actions_survive(
    app, queued_owner, language
):
    owner = queued_owner
    entered, release = threading.Event(), threading.Event()
    completed, failures, inspected = [], [], []
    rejected = []

    def background():
        entered.set()
        assert release.wait(5)

    def close_error():
        dialogs = [
            w
            for w in wx.GetTopLevelWindows()
            if isinstance(w, wx.Dialog) and w.IsModal()
        ]
        if not dialogs:
            wx.CallLater(10, close_error)
            return
        dialog = dialogs[0]
        texts = [w for w in dialog.GetChildren() if isinstance(w, wx.TextCtrl)]
        inspected.extend(w.GetValue() for w in texts if not w.IsEditable())
        assert len(owner.after_background) == MAX_PENDING_ACTIONS
        dialog.EndModal(wx.ID_OK)

    try:
        owner.submit(background, lambda _: None, "discovery", background=True)
        pump(app, entered.is_set)
        for number in range(MAX_PENDING_ACTIONS):
            owner.submit(lambda n=number: n, completed.append, "selection")
        wx.CallLater(10, close_error)
        owner.submit(
            lambda: rejected.append(True),
            lambda _: None,
            "selection",
            failed=failures.append,
        )
        assert failures == [Issue.WORK_QUEUE_FULL]
        assert inspected[0] == issue_text(Issue.WORK_QUEUE_FULL, owner._)
        release.set()
        pump(app, lambda: len(completed) == MAX_PENDING_ACTIONS and not owner.busy)
        assert completed == list(range(MAX_PENDING_ACTIONS)) and not rejected
        assert not owner.after_background
    finally:
        release.set()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_modal_save_behind_status_work_finishes_before_outer_request(app, queued_owner):
    owner = queued_owner
    release, status_entered = threading.Event(), threading.Event()
    status_release = threading.Event()
    calls, completed = [], []

    def background():
        assert release.wait(5)

    def show(_):
        dialog = wx.Dialog(owner.frame, title=owner._("Preferences"))
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(dialog, label=owner._("Working...")), 0, wx.ALL, 12)
        dialog.SetSizerAndFit(layout)

        def status():
            calls.append("status")
            status_entered.set()
            assert status_release.wait(5)

        def save():
            calls.append("save")
            return owner.service.language(Language.GERMAN)

        def request_save():
            if not status_entered.is_set():
                wx.CallLater(10, request_save)
                return
            owner.submit(save, lambda _: dialog.EndModal(wx.ID_OK), "selection")
            status_release.set()

        def begin():
            owner.submit(status, lambda _: None, "discovery", background=True)
            wx.CallLater(10, request_save)

        wx.CallAfter(begin)
        watchdog = wx.CallLater(5000, lambda: dialog.EndModal(wx.ID_CANCEL))
        try:
            completed.append(dialog.ShowModal())
        finally:
            watchdog.Stop()
            dialog.Destroy()

    try:
        owner.submit(background, lambda _: None, "discovery", background=True)
        owner.submit(lambda: calls.append("open"), show, "selection")
        owner.submit(lambda: calls.append("outer"), lambda _: None, "selection")
        release.set()
        pump(app, lambda: calls[-1:] == ["outer"] and not owner.busy)
        assert completed == [wx.ID_OK]
        assert calls == ["open", "status", "save", "outer"]
        assert owner.service.store.load().language == Language.GERMAN
        assert not owner.after_background
    finally:
        release.set()
        status_release.set()
