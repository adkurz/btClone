"""Native remote commands with real configuration readback and worker checks."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import wx
from native_context_helpers import context_command
from native_setup_helpers import read_on_worker
from test_native import pump

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Language
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.remote_form import RemoteForm


@pytest.fixture
def remote_window(app, configs, mode):
    """Own the real worker and window for one disposable private configuration."""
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
    app.Yield()
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    try:
        frame.Show()
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
        app.Yield()
        yield owner
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


class RemoteActions:
    """Drive the real menus and wait for both worker and modal completion."""

    def __init__(
        self, app: wx.App, owner: Controller, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.app, self.owner, self.patch = app, owner, monkeypatch
        self.controller = owner.remotes
        self.panel = owner.frame.remotes
        self.service = owner.configuration.service
        self.gui_thread = threading.get_ident()
        self.routes: list[str] = []
        self.reloads = 0
        self.forms = 0
        self.errors = []
        self.show_error = owner.error
        monkeypatch.setattr(owner, "error", self.errors.append)

        call = ConfigController.call
        reload_config = self.service.reload
        show_form = self.controller.workflows.form

        def checked_call(rc, route, values):
            assert threading.get_ident() != self.gui_thread, "RC I/O blocked the GUI"
            self.routes.append(route)
            return call(rc, route, values)

        def checked_reload():
            assert threading.get_ident() != self.gui_thread
            self.reloads += 1
            return reload_config()

        def finished_form(editor, **kwargs):
            show_form(editor, **kwargs)
            self.forms += 1

        monkeypatch.setattr(ConfigController, "call", checked_call)
        monkeypatch.setattr(self.service, "reload", checked_reload)
        monkeypatch.setattr(self.controller.workflows, "form", finished_form)
        monkeypatch.setattr(
            self.controller.service,
            "list",
            lambda: pytest.fail("The UI must use rows from its fresh configuration"),
        )
        monkeypatch.setattr(
            owner.configuration,
            "shared_confirmation",
            lambda caption: pytest.fail("Repeated configuration consent"),
        )
        monkeypatch.setattr(
            "btclone.ui.remote_workflows.confirmation",
            lambda *args: pytest.fail("Unexpected confirmation"),
        )

    def wait(self, after_forms: int = 0) -> None:
        # Worker idleness can precede CallAfter opening the setup form.
        pump(
            self.app,
            lambda: (
                not self.owner.busy
                and (bool(self.errors) or self.forms >= after_forms)
                and not any(
                    isinstance(window, RemoteForm) and window.IsShown()
                    for window in wx.GetTopLevelWindows()
                )
            ),
            timeout=60,
        )
        assert not self.errors

    def menu(self, key: str, *, expect_form: bool = False) -> None:
        after_forms = self.forms + int(expect_form)
        if key == "remote_create":
            frame = self.owner.frame
            frame.ProcessWindowEvent(
                wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions[key])
            )
        else:
            context_command(self.patch, self.panel.table, self.controller.captions[key])
        self.wait(after_forms)

    def rename_with_f2(self) -> None:
        event = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
        event.SetKeyCode(wx.WXK_F2)
        self.panel.table.SetFocus()
        self.app.Yield()
        self.panel.table.GetEventHandler().ProcessEvent(event)
        self.wait()

    def select(self, name: str) -> None:
        table = self.panel.table
        current = table.GetFirstSelected()
        if current >= 0:
            table.Select(current, False)
        row = next(i for i, remote in enumerate(self.panel.rows) if remote.name == name)
        table.Select(row)
        table.Focus(row)
        table.SetFocus()
        self.app.Yield()
        self.controller.enable()

    @contextmanager
    def unchanged(self, *, allow_reads: bool = False) -> Iterator[None]:
        """Cancelled edits must preserve the live file and selected identity."""

        def contents() -> bytes:
            return Path(self.service.repository.active().path).read_bytes()

        selected = self.panel.selected().remote_id
        before = read_on_worker(self.app, self.controller, contents)
        first = len(self.routes)
        yield
        if not allow_reads:
            assert len(self.routes) == first
        assert read_on_worker(self.app, self.controller, contents) == before
        assert self.panel.selected().remote_id == selected
