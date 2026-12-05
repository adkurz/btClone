"""Inline native setup with real rclone and disposable OAuth HTTP peers."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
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
from test_native import app as app
from test_native import pump

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.domain.remotes import (
    Option,
    Provider,
    Question,
    RemoteEditor,
    RemoteResult,
    RemoteSetupError,
    SetupFailureReason,
)
from btclone.infrastructure.owned_files import held_file
from btclone.ui.rclone_diagnostics import cause_text
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("locked", [False, True])
def test_add_remote_displays_native_result_and_keeps_the_main_window(
    app, native_setup, monkeypatch, mode, locked
):
    service, remotes, fixture_form, setup, _ = native_setup(
        mode, ConfigSourceMode.EXPLICIT_PATH, backend="local"
    )
    frame = setup.owner.frame
    fixture_form.Hide()
    name = "new-native-remote"
    path = Path(read_on_worker(app, setup, service.repository.active).path)
    reports, copied = [], []
    monkeypatch.setattr(
        "btclone.ui.dialogs.copy_text", lambda value: copied.append(value) or True
    )
    show_modal = wx.Dialog.ShowModal

    def inspect(dialog):
        if isinstance(dialog, RemoteForm):
            assert dialog.name == name
            wx.CallAfter(click, dialog.next)
            deadline = wx.CallLater(45000, dialog.EndModal, wx.ID_CANCEL)
            try:
                return show_modal(dialog)
            finally:
                deadline.Stop()

        def acknowledge():
            text = wx.Window.FindFocus()
            reports.append(
                (
                    dialog.IsModal() and frame.IsShown(),
                    dialog.GetParent(),
                    text.GetValue() if isinstance(text, wx.TextCtrl) else "",
                    isinstance(text, wx.TextCtrl) and not text.IsEditable(),
                )
            )
            if locked:
                copy = next(
                    child
                    for child in dialog.GetChildren()
                    if isinstance(child, wx.Button)
                    and child.GetLabel() == setup._("&Copy details")
                )
                click(copy)
            click(dialog.FindWindow(wx.ID_OK))

        parent = dialog.GetParent()
        wx.CallAfter(acknowledge)
        response = show_modal(dialog)
        if isinstance(parent, RemoteForm):
            wx.CallAfter(click, parent.cancel)
        return response

    monkeypatch.setattr(wx.Dialog, "ShowModal", inspect)
    with held_file(path) if locked else nullcontext():
        setup.workflow.form(fixture_form.editor, initial_name=name)
    pump(app, lambda: not setup.owner.busy)
    assert len(reports) == 1 and frame.IsShown() and not setup.owner.closing
    shown, parent, message, selectable = reports[0]
    assert shown and selectable
    rows = read_on_worker(app, setup, remotes.list)
    if locked:
        assert isinstance(parent, RemoteForm)
        cause = cause_text(SetupFailureReason.CONFIG_SAVE, setup._)
        assert cause in message
        assert all(row.name != name for row in rows)
        assert len(copied) == 1
        assert Issue.CONFIG_ACCESS.value in copied[0] and cause in copied[0]
        assert str(path) not in copied[0] and name not in copied[0]
    else:
        assert not copied
        assert parent == frame and name in message
        assert any(row.name == name for row in rows)


def start_browser_setup(app, form, setup, endpoint, *, automatic=False):
    assert form.name == "inline-account"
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
    assert form.step == 0
    assert not form.holders["client_id", ""].IsShownOnScreen()
    assert not form.holders["client_secret", ""].IsShownOnScreen()
    assert not form.holders["token", ""].IsShownOnScreen()
    assert setup.browser.GetValue()
    setup.browser.SetValue(automatic)
    click(form.next)
    assert form.step == 2 and "fixture-client" not in form.review.GetValue()
    assert wx.Window.FindFocus() == setup.status, focus_state(setup.status)
    pump(app, lambda: bool(setup.url) if automatic else not setup.busy, timeout=45)
    assert setup.question.option.name == "config_is_local"
    assert form.step == 2 and setup.page.IsShownOnScreen()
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
        rows = setup.owner.remotes.view.rows
        assert len(rows) == 2

        def definitions():
            return service.definitions(service.verified_active())

        expected = read_on_worker(app, setup, definitions)
        url = "http://127.0.0.1:1/changed-authorization"
        form.inputs["auth_url", ""].set_value(url)
        expected["inline-account"]["auth_url"] = url

        click(form.next)
        cancel_blocked = not cancel.IsEnabled() and other_cancel.IsEnabled()
        pump(app, lambda: not setup.busy, timeout=45)
        assert cancel_blocked
        assert setup.question.option.name == "config_refresh_token"
        reloaded = read_on_worker(app, setup, service.reload)
        revision = reloaded.binding.observation.sha256
        assert reloaded.remote_rows == tuple(
            replace(row, revision=revision) for row in rows
        )
        assert read_on_worker(app, setup, definitions) == expected

        click(cancel)
        pump(app, lambda: bool(closed), timeout=45)
        assert closed == [wx.ID_CANCEL] and remotes.setup is None
        assert setup.owner.remotes.view.rows == reloaded.remote_rows
        assert read_on_worker(app, setup, definitions) == expected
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
        assert fixture_io(app, original.read_bytes) != before and not closed
        assert launches and not consents and not form.pages[1].IsShownOnScreen()
        assert form.IsShown() and setup.busy and setup.open.IsEnabled()
        children = list(setup.page.GetChildren())
        assert isinstance(children[children.index(setup.status) - 1], wx.StaticText)
        assert "fixture-client-secret" not in setup.status.GetValue()
        click(setup.open)
        assert len(launches) == 2 and launches[0] == launches[1]
        assert fixture_io(app, original.read_bytes) != before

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
        assert fixture_io(app, original.read_bytes) != before
        assert "fixture-access-token" not in setup.status.GetValue()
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
        "expiry",
        "manual",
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
    reports = []
    monkeypatch.setattr(
        "btclone.ui.remote_setup.show_details",
        lambda *args, **kwargs: reports.append(args),
    )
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
            elif fault == "denied":
                url = (
                    "http://127.0.0.1:53682/?error=access_denied&state="
                    + launches[0].split("state=", 1)[1]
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
        if fault in {"cancel", "close", "manual"}:
            assert closed == [wx.ID_CANCEL]
            assert not reports
        else:
            assert not closed and form.IsShown() and not form.next.IsEnabled()
            assert setup.status.GetValue() and wx.Window.FindFocus() == setup.status
            assert "fixture-client-secret" not in setup.status.GetValue()
            assert "fixture-access-token" not in setup.status.GetValue()
            assert len(reports) == 1 and reports[0][0] == form
            assert reports[0][2] == setup.status.GetValue()
            if fault == "expiry":
                assert setup.status.GetValue() == setup.failure_message(Issue.TIMEOUT)
            else:
                assert (
                    cause_text(SetupFailureReason.AUTHORIZATION_DENIED, setup._)
                    in reports[0][2]
                )
            click(setup.cancel)
            assert closed == [wx.ID_CANCEL]
        assert fixture_io(app, original.read_bytes) != before and remotes.setup is None
        assert not exchanges
        assert "inline-account" in {
            r.name for r in read_on_worker(app, setup, remotes.list)
        }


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
        form.show_step(0)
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
def test_inline_arbitrary_questions_retry_private_input_and_error_redaction(
    app, monkeypatch
):
    frame = wx.Frame(None)
    form = RemoteForm(
        frame, RemoteEditor(None, Provider("unknown", "", ()), {}), lambda text: text
    )
    delivered, answers = [], []
    service = SimpleNamespace(setup=None)
    owner = SimpleNamespace(
        configuration=None,
        submit=lambda work, completed, code, **kwargs: delivered.append(
            (work, completed)
        ),
    )
    workflow = SimpleNamespace(service=service, owner=owner, _=lambda text: text)
    setup = RemoteSetup(form, workflow)
    monkeypatch.setattr(form, "EndModal", lambda code: None)
    reports = []
    monkeypatch.setattr(
        "btclone.ui.remote_setup.show_details",
        lambda *args, **kwargs: reports.append((args, kwargs)),
    )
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
            raise RemoteSetupError(
                SetupFailureReason.PERMISSION,
                provider_status=403,
                rclone_message="The provider rejected the request: original-canary",
            )

        service.answer = fail
        click(form.next)
        assert not setup.input.value()
        work, completed = delivered.pop()
        completed(work())
        assert "private-code" not in setup.status.GetValue()
        assert len(reports) == 1 and reports[0][0][0] == form
        summary, fields = reports[0][0][2], reports[0][1]["technical_details"]
        assert setup.failure_message(Issue.REMOTE_SETUP) in summary
        assert "HTTP 403" in fields and "private-code" not in fields
        assert "original-canary" in reports[0][1]["rclone_message"]
        assert "original-canary" not in fields + summary
        assert wx.Window.FindFocus() == setup.status
    finally:
        setup.dispose()
        form.dispose()
        frame.Destroy()
        app.Yield()
