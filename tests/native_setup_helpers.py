"""Shared native setup fixture with responsive preparation and worker readbacks."""

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest
import wx
from native_focus_helpers import focus_state
from test_crypt_remotes_integration import ready
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigSourceMode
from btclone.domain.models import Language
from btclone.domain.remotes import RemoteEditor
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup


def save_when_ready(form, show_modal):
    deadline = time.monotonic() + 60
    pending = [None]

    def finish():
        if form.step == 1 and form.next.IsEnabled():
            form.validate(wx.CommandEvent())
        elif time.monotonic() >= deadline:
            session = form.on_prepare.__self__
            session.service.service.cancel.set()
            form.Close()
            pending[0] = wx.CallLater(20, finish)
        else:
            pending[0] = wx.CallLater(20, finish)

    pending[0] = wx.CallLater(20, finish)
    result = show_modal(form)
    if pending[0] is not None:
        pending[0].Stop()
    assert result == wx.ID_OK
    return result


def click(button):
    button.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
    )


def read_on_worker[T](app, setup, work: Callable[[], T]) -> T:
    """Observe real fixture state on the existing worker while native events run."""
    assert not setup.owner.busy
    gui_thread = threading.get_ident()

    def checked() -> T:
        assert threading.get_ident() != gui_thread
        return work()

    future = setup.owner.executor.submit(checked)
    pump(app, future.done, timeout=45)
    return future.result()


def fixture_io[T](app, work: Callable[[], T]) -> T:
    """Observe or change independent fixture files while authorization runs.

    File snapshots/external-writer probes cannot queue behind authorization that
    is waiting for a browser response. They never access widgets or service state.
    """
    gui_thread = threading.get_ident()

    def checked() -> T:
        assert threading.get_ident() != gui_thread
        return work()

    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(checked)
        pump(app, future.done, timeout=10)
        return future.result()


@pytest.fixture
def native_setup(app, configs, monkeypatch):
    resources = []

    def create(
        mode,
        source,
        language=Language.ENGLISH,
        *,
        backend="dropbox",
        endpoint=None,
        name="inline-account",
    ):
        configs_service, remotes, root = ready(configs, mode, source, monkeypatch)
        if source == ConfigSourceMode.MANAGED_PRIVATE:
            remotes.begin("unrelated", "local", {})
        if backend == "crypt":
            remotes.begin("base", "local", {})
        if endpoint is not None:
            with remotes.controller(configs_service.verified_active()).running() as rc:
                rc.call(
                    "config/create",
                    {
                        "name": "inline-account",
                        "type": backend,
                        "parameters": {
                            "token": '{"access_token":"original-fixture-token"}',
                            "config_refresh_token": "false",
                            "auth_url": endpoint + "/authorize",
                            "token_url": endpoint + "/token",
                            "unknown_field": "preserve-existing-value",
                        },
                        "opt": {"nonInteractive": True},
                    },
                )
            configs_service.reload()
        preferences = PreferencesService(
            SqliteSettings(root / "state"), WindowsDependencies(configs_service.cancel)
        )
        preferences.select(configs_service.executable.path)
        # Complete real fixture I/O before exposing any native window. Provider
        # reads can launch password helpers and must not block the shown GUI.
        current = configs_service.reload()
        catalog = remotes.catalog()
        provider = next(p for p in catalog.providers if p.name == backend)
        editor = (
            remotes.editor(
                next(r for r in remotes.list() if r.name == "inline-account")
            )
            if endpoint is not None
            else RemoteEditor(
                None,
                provider,
                {},
                scope=(catalog.config_id, catalog.revision),
                targets=catalog.remotes,
            )
        )
        app.Yield()
        frame = MainFrame(Translation(language), language)
        owner = Controller(
            frame,
            preferences,
            activity_logger(root / "state"),
            configs_service.cancel,
            (),
            configurations=configs_service,
        )
        workflow = owner.remotes.workflows
        owner.remotes.service = workflow.service = workflow.advanced.service = remotes
        frame.Show()
        owner.configuration.render(current)
        pump(app, lambda: not owner.busy, timeout=45)
        form = RemoteForm(
            frame.remotes, editor, frame.translation.gettext, initial_name=name
        )
        setup = RemoteSetup(form, workflow, authorize_again=endpoint is not None)
        closed = []
        monkeypatch.setattr(form, "EndModal", closed.append)
        resources.append((configs_service, owner, form, setup))
        form.Show()
        app.Yield()
        expected_focus = (
            form.crypt_target.remote
            if form.crypt_target
            else next(
                (
                    field.suggestions or field.control
                    for key, field in form.inputs.items()
                    if form.holders[key].IsShownOnScreen()
                ),
                form.advanced,
            )
        )
        assert wx.Window.FindFocus() == expected_focus, focus_state(expected_focus)
        return configs_service, remotes, form, setup, closed

    yield create
    for service, owner, form, setup in resources:
        try:
            if owner.busy:
                service.cancel.set()
                pump(app, lambda owner=owner: not owner.busy, timeout=45)
            if setup.service.setup:
                read_on_worker(app, setup, setup.service.abort)
        finally:
            setup.dispose()
            form.dispose()
            owner.closing = True
            owner._dispose()
            app.Yield()
            owner.operation_activity.close(timeout=5)
            for handler in owner.logger.handlers:
                handler.close()
