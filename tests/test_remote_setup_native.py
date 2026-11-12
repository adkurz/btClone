"""Inline native setup with real rclone and disposable OAuth HTTP peers."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import wx
from native_focus_helpers import focus_state
from native_setup_helpers import click as click
from native_setup_helpers import fixture_io, read_on_worker
from native_setup_helpers import native_setup as native_setup
from remote_workflow_servers import oauth_endpoint
from test_crypt_remotes_integration import external_remote_change
from test_native import app as app
from test_native import pump

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.remotes import (
    Option,
    Provider,
    Question,
    RemoteEditor,
    RemoteResult,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup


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
    assert wx.Window.FindFocus() == setup.status, focus_state(setup.status)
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
def test_cancel_dropbox_edit_with_another_cancel_button(app, native_setup, mode):
    other = wx.Dialog(None)
    other_cancel = wx.Button(other, wx.ID_CANCEL)
    try:
        service, remotes, form, setup, closed = native_setup(
            mode, ConfigSourceMode.RCLONE_DEFAULT, endpoint="http://127.0.0.1:1"
        )
        setup.authorize_again = False
        cancel = form.FindWindow(wx.ID_CANCEL)
        original = Path(read_on_worker(app, setup, service.repository.active).path)
        before = fixture_io(app, original.read_bytes)
        rows = setup.owner.remotes.view.rows
        assert len(rows) == 2

        click(form.next)
        cancel_blocked = not cancel.IsEnabled() and other_cancel.IsEnabled()
        pump(app, lambda: not setup.busy, timeout=45)
        assert cancel_blocked
        assert setup.question.option.name == "config_refresh_token"
        assert read_on_worker(app, setup, service.repository.pending) is None
        reloaded = read_on_worker(app, setup, service.reload)
        assert reloaded.remote_rows == rows

        click(cancel)
        pump(app, lambda: bool(closed), timeout=45)
        assert closed == [wx.ID_CANCEL] and remotes.setup is None
        assert read_on_worker(app, setup, service.repository.pending) is None
        assert fixture_io(app, original.read_bytes) == before
        reloaded = read_on_worker(app, setup, lambda: service.reload(startup=True))
        assert reloaded.remote_rows == rows
    finally:
        other.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_inline_oauth_real_source_protection_matrix(
    app, native_setup, monkeypatch, mode, source
):
    language = Language.ENGLISH
    service, remotes, form, setup, closed = native_setup(mode, source, language)
    original = Path(read_on_worker(app, setup, service.repository.active).path)
    before = fixture_io(app, original.read_bytes)
    before_definitions = read_on_worker(
        app, setup, lambda: service.definitions(service.verified_active())
    )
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
        assert fixture_io(app, original.read_bytes) == before and not closed
        assert launches and not consents and not form.pages[2].IsShownOnScreen()
        assert form.IsShown() and setup.busy and setup.open.IsEnabled()
        children = list(setup.page.GetChildren())
        assert isinstance(children[children.index(setup.status) - 1], wx.StaticText)
        assert "fixture-client-secret" not in setup.status.GetValue()
        click(setup.open)
        assert len(launches) == 2 and launches[0] == launches[1]
        assert fixture_io(app, original.read_bytes) == before

        def browser():
            with httpx.Client(
                follow_redirects=True, trust_env=False, timeout=5
            ) as peer:
                return peer.get(launches[0]).status_code

        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(browser)
            pump(app, future.done, timeout=10)
            assert future.result() == 200
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready and form.step == 2 and not closed and not consents
        assert (
            fixture_io(app, original.read_bytes) == before
            and not remotes.auth_committing.is_set()
        )
        assert form.next.GetLabel() == form._("&Save remote")
        assert "fixture-access-token" not in form.review.GetValue()
        click(form.next)
        pump(app, lambda: bool(closed), timeout=45)
        assert not consents
        assert closed == [wx.ID_OK] and setup.result.question is None
        definitions = read_on_worker(
            app, setup, lambda: service.definitions(service.verified_active())
        )
        assert (
            json.loads(definitions["inline-account"]["token"])["access_token"]
            == "fixture-access-token"
        )
        assert {
            key: value for key, value in definitions.items() if key != "inline-account"
        } == before_definitions
        assert (
            read_on_worker(app, setup, service.repository.active).observation.protection
            == mode
        )
        assert read_on_worker(app, setup, service.repository.active).path == str(
            original
        )
        assert len(exchanges) == 1 and remotes.setup is None


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("language", [Language.ENGLISH])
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
    app, native_setup, monkeypatch, fault, language
):
    service, remotes, form, setup, closed = native_setup(
        ConfigProtectionMode.PLAINTEXT, ConfigSourceMode.EXPLICIT_PATH, language
    )
    original = Path(read_on_worker(app, setup, service.repository.active).path)
    before = fixture_io(app, original.read_bytes)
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
                    before = fixture_io(
                        app,
                        lambda: external_remote_change(
                            remotes, "create", "inline-account", {}, type="local"
                        ),
                    )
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

                    future = workers.submit(browser)
                    pump(app, future.done, timeout=10)
                    future.result()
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
                assert setup.status.GetValue() == setup.failure_message(Issue.TIMEOUT)
            click(setup.cancel)
            assert closed == [wx.ID_CANCEL]
        assert fixture_io(app, original.read_bytes) == before and remotes.setup is None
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
    path = Path(read_on_worker(app, setup, service.repository.active).path)
    before = fixture_io(app, path.read_bytes)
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
    assert fixture_io(app, path.read_bytes) == before and remotes.setup is not None
    click(form.back)
    pump(app, lambda: not setup.busy, timeout=45)
    assert form.step == 1 and not setup.started and remotes.setup is None
    assert form.inputs["nounc", ""].value() == "true"
    assert fixture_io(app, path.read_bytes) == before and not read_on_worker(
        app, setup, service.repository.pending
    )
    click(form.next)
    pump(app, lambda: not setup.busy, timeout=45)
    assert setup.ready and not launches
    assert fixture_io(app, path.read_bytes) == before and not closed
    click(setup.cancel)
    pump(app, lambda: not setup.busy, timeout=45)
    assert closed == [wx.ID_CANCEL] and remotes.setup is None
    assert fixture_io(app, path.read_bytes) == before and not read_on_worker(
        app, setup, service.repository.pending
    )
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
        submit=lambda work, completed, code, **kwargs: delivered.append(
            (work, completed)
        )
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


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("poll_first", [False, True])
def test_inline_commit_waits_for_outcome_without_cancelling(
    app, monkeypatch, language, poll_first
):
    translation = Translation(language)
    frame = wx.Frame(None)
    form = RemoteForm(
        frame,
        RemoteEditor(None, Provider("unknown", "", ()), {}),
        translation.gettext,
    )
    service = SimpleNamespace(
        auth_committing=threading.Event(),
        auth_cancel=threading.Event(),
        auth_gate=threading.Lock(),
    )
    workflow = SimpleNamespace(service=service, owner=None, _=translation.gettext)
    setup = RemoteSetup(form, workflow)
    closed = []
    monkeypatch.setattr(form, "EndModal", closed.append)
    try:
        form.Show()
        setup.started = setup.busy = setup.authorizing = True
        service.auth_committing.set()
        if poll_first:
            setup.poll(None)
        setup.close(wx.CommandEvent())
        assert not setup.cancel.IsEnabled() and not setup.open.IsEnabled()
        assert setup.status.GetValue() == translation.gettext(
            "Setup validation has finished and saving has started. Waiting for the verified save outcome; cancellation is no longer available."
        )
        assert not service.auth_cancel.is_set() and not setup.cancelled and not closed
        assert setup.busy and form.IsShown()
    finally:
        setup.dispose()
        form.dispose()
        frame.Destroy()
        app.Yield()
