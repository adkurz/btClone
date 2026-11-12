"""The shared assistant renews real candidate tokens without config prompts."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
import wx
from native_focus_helpers import focus_state
from native_setup_helpers import fixture_io, read_on_worker
from remote_workflow_servers import oauth_endpoint
from test_crypt_remotes_integration import external_remote_change
from test_native import app as app
from test_native import pump
from test_remote_setup_native import click
from test_remote_setup_native import native_setup as native_setup

from btclone.application import config_commit
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, Language
from btclone.domain.remotes import Option, Provider
from btclone.infrastructure.config_files import observe
from btclone.ui.messages import issue_text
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
    language = Language.ENGLISH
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
        fixture_io(
            app,
            lambda: external_remote_change(
                remotes, "create", "added-outside", {}, type="local"
            ),
        )
        definitions["added-outside"] = {"type": "local"}
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert closed == [wx.ID_OK] and not consents and remotes.setup is None
        assert len(exchanges) == 1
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
    "fault",
    [
        "cancel_browser",
        "cancel_review",
        "back",
        "external_write",
        "external_write_cleanup",
    ],
)
def test_reauthorization_preserves_original_before_save(
    app, native_setup, monkeypatch, mode, fault
):
    external_write = fault in {"external_write", "external_write_cleanup"}
    cleanup_failure = fault == "external_write_cleanup"
    with oauth_endpoint() as (endpoint, exchanges):
        service, remotes, form, setup, closed = native_setup(
            mode, ConfigSourceMode.EXPLICIT_PATH, Language.ENGLISH, endpoint=endpoint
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
            if external_write:
                draft = Path(remotes.setup.pending.candidate)
                child = draft.parent / "keep.txt"
                if cleanup_failure:
                    fixture_io(app, lambda: child.write_bytes(b"unrecognized file"))
                write = MagicMock(wraps=config_commit.commit_bytes)
                monkeypatch.setattr(config_commit, "commit_bytes", write)
                before = fixture_io(
                    app,
                    lambda: external_remote_change(
                        remotes,
                        "update",
                        "inline-account",
                        {
                            "description": "updated outside",
                            "config_refresh_token": "false",
                        },
                        opt={"nonInteractive": True},
                    ),
                )
                click(form.next)
            elif fault == "back":
                click(form.back)
            else:
                click(setup.cancel)
        pump(app, lambda: not setup.busy, timeout=45)
        assert fixture_io(app, path.read_bytes) == before and remotes.setup is None
        assert len(exchanges) == (0 if fault == "cancel_browser" else 1)
        if external_write:
            assert not closed
            conflict = issue_text(Issue.CONFIG_CONFLICT, setup._)
            if cleanup_failure:
                assert not setup.status.IsEditable()
                assert wx.Window.FindFocus() == setup.status, focus_state(setup.status)
                setup.status.SelectAll()
                primary, _, warning = setup.status.GetStringSelection().partition(
                    "\n\n"
                )
                assert primary == conflict and warning == issue_text(
                    Issue.CLEANUP, setup._
                )
                assert setup.owner.events[-1].issue == Issue.CONFIG_CONFLICT
            else:
                assert setup.status.GetValue() == conflict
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
        assert pending is None
        if external_write:
            # Source validation precedes write intent. No live write was tried,
            # so there is no uncertain publication to retain for recovery.
            write.assert_not_called()
            if cleanup_failure:
                assert not fixture_io(app, draft.exists)
                assert fixture_io(app, child.read_bytes) == b"unrecognized file"
            else:
                assert not fixture_io(app, draft.parent.exists)


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_reauthorization_retains_recovery_after_late_external_edit(
    app, native_setup, monkeypatch, mode
):
    with oauth_endpoint() as (endpoint, exchanges):
        service, remotes, form, setup, closed = native_setup(
            mode, ConfigSourceMode.EXPLICIT_PATH, Language.ENGLISH, endpoint=endpoint
        )
        path = Path(read_on_worker(app, setup, service.repository.active).path)
        before = fixture_io(app, path.read_bytes)
        monkeypatch.setattr(wx, "LaunchDefaultBrowser", lambda url: True)
        start(app, form, setup)
        complete_browser(app, setup.url)
        pump(app, lambda: not setup.busy, timeout=45)
        assert setup.ready and fixture_io(app, path.read_bytes) == before
        draft = Path(remotes.setup.pending.candidate)
        changed = before + b"\n# independent update after write intent must survive\n"
        commit_bytes = config_commit.commit_bytes
        intents = []

        def edit_before_write(target, expected, data):
            # Inject only the timing of an independent writer. Keep the real
            # held-file comparison, so it must reject these changed bytes.
            pending = service.repository.pending()
            assert pending is not None and pending.phase == "commit_intent"
            assert target == path and Path(pending.candidate) == draft
            intents.append(pending)
            target.write_bytes(changed)
            return commit_bytes(target, expected, data)

        monkeypatch.setattr(config_commit, "commit_bytes", edit_before_write)
        click(form.next)
        pump(app, lambda: not setup.busy, timeout=45)
        assert len(intents) == 1 and len(exchanges) == 1
        assert not closed and remotes.setup is None
        assert setup.status.GetValue() == setup.failure_message(Issue.CONFIG_CONFLICT)
        assert fixture_io(app, path.read_bytes) == changed
        pending = read_on_worker(app, setup, service.repository.pending)
        assert pending == intents[0]
        assert pending.after.observation.protection == mode
        assert read_on_worker(app, setup, lambda: observe(draft).protection) == mode
        reloaded = read_on_worker(app, setup, lambda: service.reload(startup=True))
        assert reloaded.state == ConfigState.RECOVERY
        assert read_on_worker(app, setup, service.repository.pending) == pending
        assert fixture_io(app, draft.is_file)
        assert fixture_io(app, path.read_bytes) == changed
