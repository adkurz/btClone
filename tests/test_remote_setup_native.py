"""Inline native setup with real rclone and disposable OAuth HTTP peers."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import wx
from phase5_servers import oauth_endpoint
from test_native import app as app
from test_native import pump
from test_phase5_remotes import ready

from btclone.application.services import PreferencesService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.remotes import (
    Option,
    Provider,
    Question,
    RemoteEditor,
    RemoteResult,
)
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup


def click(button):
    button.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
    )


@pytest.fixture
def native_setup(app, configs, monkeypatch):
    resources = []

    def create(
        mode, source, language=Language.ENGLISH, *, backend="dropbox", endpoint=None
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
        frame = MainFrame(Translation(language), language)
        owner = Controller(
            frame,
            preferences,
            activity_logger(root / "state"),
            configs_service.cancel,
            (),
            configurations=configs_service,
        )
        frame.Show()
        owner.configuration.render(configs_service.reload())
        pump(app, lambda: not owner.busy, timeout=45)
        workflow = owner.remotes.workflows
        owner.remotes.service = workflow.service = workflow.advanced.service = remotes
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
        form = RemoteForm(
            frame.remotes,
            editor,
            frame.translation.gettext,
        )
        setup = RemoteSetup(form, workflow, authorize_again=endpoint is not None)
        closed = []
        monkeypatch.setattr(form, "EndModal", closed.append)
        resources.append((configs_service, owner, frame, form, setup))
        form.Show()
        app.Yield()
        return configs_service, remotes, form, setup, closed

    yield create
    for service, owner, frame, form, setup in resources:
        if owner.busy:
            service.cancel.set()
            pump(app, lambda owner=owner: not owner.busy, timeout=45)
        if setup.service.setup:
            setup.service.abort()
        setup.dispose()
        form.dispose()
        app.Yield()
        frame.Close()
        app.Yield()
        for handler in owner.logger.handlers:
            handler.close()


def start_browser_setup(app, form, setup, endpoint, *, automatic=False):
    form.name.ChangeValue("inline-account")
    values = {
        "auth_url": endpoint + "/authorize",
        "token_url": endpoint + "/token",
    }
    if not automatic:
        values.update(
            client_id="fixture-client-id", client_secret="fixture-client-secret"
        )
    for name, value in values.items():
        form.inputs[name, ""].set_value(value)
    click(form.next)
    assert form.step == 1
    assert not form.holders["client_id", ""].IsShownOnScreen()
    assert not form.holders["client_secret", ""].IsShownOnScreen()
    assert not form.holders["token", ""].IsShownOnScreen()
    assert setup.browser.GetValue()
    setup.browser.SetValue(automatic)
    click(form.next)
    assert form.step == 3 and "fixture-client" not in form.review.GetValue()
    assert wx.Window.FindFocus() == setup.status
    pump(app, lambda: bool(setup.url) if automatic else not setup.busy, timeout=45)
    assert setup.question.option.name == "config_is_local"
    assert form.step == 3 and setup.page.IsShownOnScreen()
    assert isinstance(setup.status, wx.TextCtrl)
    assert setup.status.GetWindowStyle() & wx.TE_READONLY
    assert not form.back.IsEnabled() and setup.manual.IsShownOnScreen()
    if not automatic:
        assert form.next.GetLabel() == form._("&Sign in with browser")


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_inline_oauth_real_source_protection_matrix(
    app, native_setup, monkeypatch, mode, source
):
    language = (
        Language.GERMAN if mode == ConfigProtectionMode.ENCRYPTED else Language.ENGLISH
    )
    service, remotes, form, setup, closed = native_setup(mode, source, language)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    before_definitions = service.definitions(service.verified_active())
    launches = []
    consents = []
    monkeypatch.setattr(
        setup.owner.configuration,
        "shared_confirmation",
        lambda message: consents.append(message) or False,
    )
    monkeypatch.setattr(
        wx, "LaunchDefaultBrowser", lambda url: launches.append(url) or True
    )
    with oauth_endpoint() as (endpoint, exchanges):
        start_browser_setup(app, form, setup, endpoint, automatic=True)
        assert (
            not {"client_id", "client_secret", "token"}
            & remotes.setup.parameters.keys()
        )
        assert original.read_bytes() == before and not closed
        assert launches and not consents and not form.pages[2].IsShownOnScreen()
        assert form.IsShown() and setup.busy and setup.open.IsEnabled()
        children = list(setup.page.GetChildren())
        assert isinstance(children[children.index(setup.status) - 1], wx.StaticText)
        assert "fixture-client-secret" not in setup.status.GetValue()
        click(setup.open)
        assert len(launches) == 2 and launches[0] == launches[1]
        assert original.read_bytes() == before

        def browser():
            with httpx.Client(
                follow_redirects=True, trust_env=False, timeout=5
            ) as peer:
                return peer.get(launches[0]).status_code

        with ThreadPoolExecutor(max_workers=1) as workers:
            assert workers.submit(browser).result(timeout=10) == 200
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready and form.step == 2 and not closed and not consents
        assert original.read_bytes() == before and not remotes.auth_committing.is_set()
        assert form.next.GetLabel() == form._("&Save remote")
        assert "fixture-access-token" not in form.review.GetValue()
        click(form.next)
        pump(app, lambda: bool(closed), timeout=45)
        assert not consents
        assert closed == [wx.ID_OK] and setup.result.question is None
        definitions = service.definitions(service.verified_active())
        assert (
            json.loads(definitions["inline-account"]["token"])["access_token"]
            == "fixture-access-token"
        )
        assert {
            key: value for key, value in definitions.items() if key != "inline-account"
        } == before_definitions
        assert service.repository.active().observation.protection == mode
        assert service.repository.active().path == str(original)
        assert len(exchanges) == 1 and remotes.setup is None


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize(
    "fault",
    [
        "cancel",
        "close",
        "denied",
        "external_write",
        "expiry",
        "manual",
        "cancel_after_login",
    ],
)
def test_inline_oauth_original_preserved_and_selectable_failure(
    app, native_setup, monkeypatch, fault
):
    service, remotes, form, setup, closed = native_setup(
        ConfigProtectionMode.PLAINTEXT, ConfigSourceMode.EXPLICIT_PATH
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    launches = []
    monkeypatch.setattr(
        wx, "LaunchDefaultBrowser", lambda url: launches.append(url) or True
    )
    with oauth_endpoint() as (endpoint, exchanges):
        start_browser_setup(app, form, setup, endpoint)
        if fault == "manual":
            click(setup.manual)
            pump(app, lambda: not setup.busy, timeout=25)
            assert setup.question.option.name == "config_token"
            assert setup.input.control.GetWindowStyle() & wx.TE_PASSWORD
            assert not setup.input.value() and not setup.question.option.help
            assert not setup.open.IsShown() and not closed
            click(setup.cancel)
        else:
            if fault == "expiry":
                import time

                remotes.setup.started = time.monotonic() - 599
            click(form.next)
            pump(app, lambda: bool(launches), timeout=25)
            if fault in {"cancel", "close"}:
                if fault == "close":
                    form.Close()
                else:
                    click(setup.cancel)
                assert not closed and setup.busy and not setup.cancel.IsEnabled()
            elif fault in {"denied", "external_write", "cancel_after_login"}:
                if fault == "external_write":
                    before += b"\n# independent change during inline sign-in\n"
                    original.write_bytes(before)
                url = launches[0]
                if fault == "denied":
                    url = (
                        "http://127.0.0.1:53682/?error=access_denied&state="
                        + url.split("state=", 1)[1]
                    )
                with ThreadPoolExecutor(max_workers=1) as workers:

                    def browser():
                        with httpx.Client(
                            follow_redirects=True, trust_env=False, timeout=5
                        ) as peer:
                            peer.get(url)

                    workers.submit(browser).result(timeout=10)
        pump(app, lambda: not setup.busy, timeout=45)
        if fault in {"external_write", "cancel_after_login"}:
            assert setup.ready and not closed and form.step == 2
            click(setup.cancel if fault == "cancel_after_login" else form.next)
            pump(app, lambda: not setup.busy, timeout=45)
        if fault in {"cancel", "close", "manual", "cancel_after_login"}:
            assert closed == [wx.ID_CANCEL]
        else:
            assert not closed and form.IsShown() and not form.next.IsEnabled()
            assert setup.status.GetValue() and wx.Window.FindFocus() == setup.status
            assert "fixture-client-secret" not in setup.status.GetValue()
            assert "fixture-access-token" not in setup.status.GetValue()
            if fault == "expiry":
                assert "Remote setup timed out" in setup.status.GetValue()
            click(setup.cancel)
            assert closed == [wx.ID_CANCEL]
        assert original.read_bytes() == before and remotes.setup is None
        assert len(exchanges) == (
            1 if fault in {"external_write", "cancel_after_login"} else 0
        )


@pytest.mark.native
def test_optional_overrides_are_advanced_but_required_credentials_stay_visible(app):
    frame = wx.Frame(None)
    form = RemoteForm(
        frame,
        RemoteEditor(
            None,
            Provider(
                "unknown-provider",
                "",
                (
                    Option("token", "", sensitive=True),
                    Option("client_id", ""),
                    Option("client_secret", "", password=True),
                    Option("required_token", "", required=True, sensitive=True),
                ),
            ),
            {},
        ),
        lambda text: text,
    )
    try:
        form.Show()
        form.show_step(1)
        app.Yield()
        assert form.holders["required_token", ""].IsShownOnScreen()
        assert not form.holders["client_id", ""].IsShownOnScreen()
        assert not form.holders["token", ""].IsShownOnScreen()
        form.advanced.SetValue(True)
        form.variants()
        assert form.holders["token", ""].IsShownOnScreen()
        assert form.inputs["token", ""].control.GetWindowStyle() & wx.TE_PASSWORD
    finally:
        form.dispose()
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.integration
def test_non_oauth_next_prepares_draft_and_back_or_cancel_discards_it(
    app, native_setup, monkeypatch
):
    service, remotes, form, setup, closed = native_setup(
        ConfigProtectionMode.PLAINTEXT, ConfigSourceMode.EXPLICIT_PATH, backend="local"
    )
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    launches, consents = [], []
    monkeypatch.setattr(
        wx, "LaunchDefaultBrowser", lambda url: launches.append(url) or True
    )
    monkeypatch.setattr(
        setup.owner.configuration,
        "shared_confirmation",
        lambda message: consents.append(message) or False,
    )
    form.name.ChangeValue("native-draft")
    click(form.next)
    form.advanced.SetValue(True)
    form.variants()
    form.inputs["nounc", ""].set_value("true")
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    assert (
        setup.ready and form.step == 2 and not closed and not launches and not consents
    )
    assert path.read_bytes() == before and remotes.setup is not None
    click(form.back)
    pump(app, lambda: not setup.busy, timeout=45)
    assert form.step == 1 and not setup.started and remotes.setup is None
    assert form.inputs["nounc", ""].value() == "true"
    assert path.read_bytes() == before and not service.repository.pending()
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    assert setup.ready and not launches
    assert path.read_bytes() == before and not closed
    click(setup.cancel)
    pump(app, lambda: not setup.busy, timeout=45)
    assert closed == [wx.ID_CANCEL] and remotes.setup is None
    assert path.read_bytes() == before and not service.repository.pending()
    assert not consents


@pytest.mark.native
def test_inline_arbitrary_questions_retry_private_input_and_error_redaction(
    app, monkeypatch
):
    frame = wx.Frame(None)
    form = RemoteForm(
        frame, RemoteEditor(None, Provider("unknown", "", ()), {}), lambda text: text
    )
    delivered, answers = [], []
    service = SimpleNamespace(auth_committing=threading.Event(), setup=None)
    owner = SimpleNamespace(
        submit=lambda work, completed, code: delivered.append((work, completed))
    )
    workflow = SimpleNamespace(service=service, owner=owner, _=lambda text: text)
    setup = RemoteSetup(form, workflow)
    monkeypatch.setattr(form, "EndModal", lambda code: None)
    try:
        form.Show()
        setup.show_question(
            Question(
                Option(
                    "container",
                    "Provider selection",
                    required=True,
                    examples=(("first", "First container"),),
                    exclusive=True,
                ),
                retry=True,
            )
        )
        assert isinstance(setup.input.control, wx.Choice)
        assert not setup.manual.IsShownOnScreen() and not setup.open.IsShownOnScreen()
        click(form.next)
        assert not delivered and "invalid" in setup.status.GetValue()
        setup.input.set_value("first")
        service.answer = lambda question, value: (
            answers.append(value)
            or RemoteResult(
                question=Question(
                    Option(
                        "config_verification_code",
                        "",
                        sensitive=True,
                        private_input=True,
                    )
                )
            )
        )
        click(form.next)
        work, completed = delivered.pop()
        completed(work())
        assert answers == ["first"]
        assert setup.input.control.GetWindowStyle() & wx.TE_PASSWORD
        assert wx.Window.FindFocus() == setup.input.control
        setup.input.set_value("private-code-never-display")

        def fail(question, value):
            raise OperationError(Issue.REMOTE_SETUP)

        service.answer = fail
        click(form.next)
        assert not setup.input.value()
        work, completed = delivered.pop()
        completed(work())
        assert "private-code" not in setup.status.GetValue()
        assert "could not be validated" in setup.status.GetValue()
        assert wx.Window.FindFocus() == setup.status
    finally:
        setup.dispose()
        form.dispose()
        frame.Destroy()
        app.Yield()
