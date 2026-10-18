"""The shared assistant renews real candidate tokens without config prompts."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import wx
from native_focus_helpers import focus_state
from native_setup_helpers import fixture_io, read_on_worker
from phase5_servers import oauth_endpoint
from test_native import app as app
from test_native import pump
from test_remote_setup_native import click
from test_remote_setup_native import native_setup as native_setup

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, Language
from btclone.domain.remotes import Option, Provider
from btclone.ui.remote_workflows import RemoteWorkflows


@pytest.mark.native
@pytest.mark.parametrize("supported", [False, True])
def test_menu_opens_shared_assistant_without_configuration_consent(
    app, monkeypatch, supported
):
    remote = object()
    editor = SimpleNamespace(
        provider=Provider("dynamic", "", (Option("token", ""),) if supported else ()),
        passwords={"pass": "private-fixture-password"},
    )
    opened, selected, consents, errors = [], [], [], []
    view = SimpleNamespace(selected=lambda: remote)
    service = SimpleNamespace(editor=lambda remote: selected.append(remote) or editor)
    owner = SimpleNamespace(
        submit=lambda work, completed, _: completed(work()),
        error=errors.append,
        configuration=SimpleNamespace(
            shared_confirmation=lambda message: consents.append(message) or False
        ),
    )
    workflow = RemoteWorkflows(
        SimpleNamespace(
            owner=owner,
            service=service,
            view=view,
            _=lambda text: text,
            allowed=lambda action: True,
        )
    )
    monkeypatch.setattr(
        workflow, "form", lambda value, **kwargs: opened.append((value, kwargs))
    )
    workflow.advanced.reauthorize()
    assert not opened  # Leave the owner's result callback before entering a modal loop.
    app.Yield()
    assert opened == ([(editor, {"authorize_again": True})] if supported else [])
    assert errors == ([] if supported else [Issue.REMOTE_UNSUPPORTED])
    if not supported:
        assert not editor.passwords
    assert selected == [remote] and not consents


def start(app, form, setup):
    click(form.next)
    assert form.step == 1 and not form.name.IsEditable()
    click(form.next)
    pump(app, lambda: bool(setup.url) or not setup.busy, timeout=45)
    assert setup.question.option.name == "config_is_local"
    assert setup.busy and setup.url and setup.input is None
    assert wx.Window.FindFocus() == setup.status, focus_state(setup.status)


def complete_browser(app, url):
    with ThreadPoolExecutor(max_workers=1) as worker:

        def browse():
            with httpx.Client(
                trust_env=False, follow_redirects=True, timeout=5
            ) as peer:
                return peer.get(url).status_code

        future = worker.submit(browse)
        pump(app, future.done, timeout=10)
        assert future.result() == 200


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_reauthorization_shared_source_protection_flow(
    app, native_setup, monkeypatch, mode, source
):
    language = (
        Language.GERMAN if mode == ConfigProtectionMode.ENCRYPTED else Language.ENGLISH
    )
    with oauth_endpoint() as (endpoint, exchanges):
        service, remotes, form, setup, closed = native_setup(
            mode, source, language, endpoint=endpoint
        )
        path = Path(read_on_worker(app, setup, service.repository.active).path)
        before = fixture_io(app, path.read_bytes)
        definitions = read_on_worker(
            app, setup, lambda: service.definitions(service.verified_active())
        )
        identity = form.editor.remote.remote_id
        launches, consents, questions = [], [], []
        monkeypatch.setattr(
            wx, "LaunchDefaultBrowser", lambda url: launches.append(url) or True
        )
        monkeypatch.setattr(
            setup.owner.configuration,
            "shared_confirmation",
            lambda message: consents.append(message) or False,
        )
        show_question = setup.show_question
        monkeypatch.setattr(
            setup,
            "show_question",
            lambda q: questions.append(q.option.name) or show_question(q),
        )
        form.advanced.SetValue(True)
        form.variants()
        form.inputs["client_id", ""].set_value("updated-fixture-client-id")
        definitions["inline-account"]["client_id"] = "updated-fixture-client-id"
        start(app, form, setup)
        assert questions == ["config_is_local"] and len(launches) == 1
        assert (
            fixture_io(app, path.read_bytes) == before and not closed and not consents
        )
        complete_browser(app, launches[0])
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready and form.step == 2 and not closed
        assert fixture_io(app, path.read_bytes) == before and len(exchanges) == 1
        assert wx.Window.FindFocus() == form.review, focus_state(form.review)
        assert "fixture-access-token" not in form.review.GetValue()
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert closed == [wx.ID_OK] and not consents and remotes.setup is None
        after = read_on_worker(
            app, setup, lambda: service.definitions(service.verified_active())
        )
        assert (
            json.loads(after["inline-account"].pop("token"))["access_token"]
            == "fixture-access-token"
        )
        definitions["inline-account"].pop("token")
        assert after == definitions
        account = next(
            r
            for r in read_on_worker(app, setup, remotes.list)
            if r.name == "inline-account"
        )
        assert account.remote_id == identity
        assert read_on_worker(app, setup, service.repository.active).path == str(path)
        assert (
            read_on_worker(app, setup, service.repository.active).observation.protection
            == mode
        )
        assert not read_on_worker(app, setup, service.repository.pending)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "fault", ["cancel_browser", "cancel_review", "back", "external_write"]
)
def test_reauthorization_preserves_original_before_save(
    app, native_setup, monkeypatch, mode, fault
):
    with oauth_endpoint() as (endpoint, exchanges):
        service, remotes, form, setup, closed = native_setup(
            mode, ConfigSourceMode.EXPLICIT_PATH, Language.GERMAN, endpoint=endpoint
        )
        path = Path(read_on_worker(app, setup, service.repository.active).path)
        before = fixture_io(app, path.read_bytes)
        monkeypatch.setattr(wx, "LaunchDefaultBrowser", lambda url: True)
        start(app, form, setup)
        if fault == "cancel_browser":
            click(setup.cancel)
        else:
            complete_browser(app, setup.url)
            pump(app, lambda: not setup.busy, timeout=45)
            assert setup.ready and fixture_io(app, path.read_bytes) == before
            if fault == "external_write":
                before += b"\n# independent update must survive\n"
                fixture_io(app, lambda: path.write_bytes(before))
                click(form.next)
            elif fault == "back":
                click(form.back)
            else:
                click(setup.cancel)
        pump(app, lambda: not setup.busy, timeout=45)
        assert fixture_io(app, path.read_bytes) == before and remotes.setup is None
        assert len(exchanges) == (0 if fault == "cancel_browser" else 1)
        if fault == "external_write":
            assert not closed and setup.status.GetValue() == setup.failure_message(
                Issue.CONFIG_CONFLICT
            )
        elif fault == "back":
            assert form.step == 1 and not setup.started and not closed
            click(form.next)
            pump(app, lambda: bool(setup.url) or not setup.busy, timeout=45)
            assert setup.question.option.name == "config_is_local" and setup.busy
            click(setup.cancel)
            pump(app, lambda: not setup.busy, timeout=45)
            assert fixture_io(app, path.read_bytes) == before and closed == [
                wx.ID_CANCEL
            ]
        else:
            assert closed == [wx.ID_CANCEL]
        pending = read_on_worker(app, setup, service.repository.pending)
        if fault == "external_write":
            assert pending is not None and pending.phase == "commit_intent"
            assert fixture_io(app, Path(pending.candidate).is_file)
            assert pending.after.observation.protection == mode
        else:
            assert pending is None
