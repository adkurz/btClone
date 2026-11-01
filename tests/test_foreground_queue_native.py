"""Real worker/native delivery preserves queued saves and exposes saturation."""

import threading

import pytest
import wx
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.models import Issue, Language, OperationError
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import MAX_PENDING_ACTIONS, Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text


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
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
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
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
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
        assert language != Language.GERMAN or inspected[0] != issue_text(
            Issue.WORK_QUEUE_FULL, lambda s: s
        )
        release.set()
        pump(app, lambda: len(completed) == MAX_PENDING_ACTIONS and not owner.busy)
        assert completed == list(range(MAX_PENDING_ACTIONS)) and not rejected
        assert not owner.after_background
    finally:
        release.set()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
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
