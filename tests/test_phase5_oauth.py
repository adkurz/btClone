"""Actual rclone OAuth with test-only HTTP peers; no provider-account acceptance."""

import json
import queue
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from phase5_servers import oauth_endpoint
from test_phase5_remotes import ready, selected

from rclone_manager.application.remote_oauth import reauthorize, request_cancel
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError


def browser_question(remotes, result):
    for _ in range(30):
        assert result.question is not None
        question = result.question
        if question.option.name == "config_is_local":
            return question
        assert question.option.kind == "bool", question.option.name
        result = remotes.answer(question, "true")
    pytest.fail("No browser question from the selected rclone")


def begin(remotes, endpoint):
    result = remotes.begin(
        "account",
        "dropbox",
        {
            "client_id": "fixture-client-id",
            "client_secret": "fixture-client-secret",
            "auth_url": endpoint + "/authorize",
            "token_url": endpoint + "/token",
        },
    )
    return browser_question(remotes, result)


def complete(remotes, question, action=None):
    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(remotes.answer, question, "true")
        url = wait_url(remotes, future)
        if action:
            action()
        with httpx.Client(follow_redirects=True, trust_env=False, timeout=5) as browser:
            response = browser.get(url)
            assert response.status_code == 200
        return future.result(timeout=20)


def wait_url(remotes, future):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            return remotes.auth_urls.get(timeout=0.1)
        except queue.Empty:
            if future.done():
                future.result()
                pytest.fail("Authorization finished without a URL")
    remotes.auth_cancel.set()
    pytest.fail("Authorization URL was not published")


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_oauth_candidate_complete_reauthorize(configs, monkeypatch, mode, source):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    original = Path(service.repository.active().path)
    before = service.definitions(service.verified_active())
    with oauth_endpoint() as (endpoint, exchanges):
        question = begin(remotes, endpoint)
        assert service.definitions(service.repository.active()) == before
        result = complete(remotes, question)
        assert result.question is None
        definitions = service.definitions(service.verified_active())
        assert (
            json.loads(definitions["account"]["token"])["access_token"]
            == "fixture-access-token"
        )
        assert "config_auth_no_browser" not in definitions["account"]
        assert definitions.get("unrelated") == before.get("unrelated")
        assert service.repository.active().path == str(original)
        assert service.repository.active().observation.protection == mode
        assert len(exchanges) == 1
        question = browser_question(
            remotes, reauthorize(remotes, selected(remotes, "account"))
        )
        assert complete(remotes, question).question is None
        assert len(exchanges) == 2
        assert service.repository.active().observation.protection == mode
        account = selected(remotes, "account")
        stored = service.definitions(service.verified_active())["account"]
        identity = account.remote_id
        remotes.basic("duplicate", account, "account-copy")
        assert service.definitions(service.verified_active())["account-copy"] == stored
        remotes.basic("rename", selected(remotes, "account"), "account-renamed")
        assert selected(remotes, "account-renamed").remote_id == identity
        assert (
            service.definitions(service.verified_active())["account-renamed"] == stored
        )
        assert len(exchanges) == 2
        for path in service.repository.directory.rglob("*"):
            if path.is_file() and path.suffix not in {".conf"}:
                data = path.read_bytes()
                assert (
                    b"fixture-access-token" not in data
                    and b"fixture-client-secret" not in data
                )


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["cancel", "expiry", "external_write", "denied"])
def test_real_oauth_abort_expire_conflict(configs, monkeypatch, fault):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    with oauth_endpoint() as (endpoint, exchanges):
        question = begin(remotes, endpoint)
        with ThreadPoolExecutor(max_workers=1) as worker:
            if fault == "expiry":
                remotes.setup.started = time.monotonic() - 599
            future = worker.submit(remotes.answer, question, "true")
            url = wait_url(remotes, future)
            if fault == "cancel":
                remotes.auth_cancel.set()
            elif fault in {"external_write", "denied"}:
                if fault == "external_write":
                    before += b"\n# latest independent token update must survive\n"
                    original.write_bytes(before)
                with httpx.Client(
                    trust_env=False, follow_redirects=True, timeout=5
                ) as browser:
                    if fault == "denied":
                        state = url.split("state=", 1)[1]
                        browser.get(
                            "http://127.0.0.1:53682/?error=access_denied&state=" + state
                        )
                    else:
                        browser.get(url)
            with pytest.raises(OperationError) as error:
                future.result(timeout=20)
            assert (
                error.value.issue
                == {
                    "cancel": Issue.CANCELLED,
                    "expiry": Issue.TIMEOUT,
                    "external_write": Issue.CONFIG_CONFLICT,
                    "denied": Issue.REMOTE_SETUP,
                }[fault]
            )
        assert original.read_bytes() == before
        assert not service.repository.pending() or fault == "external_write"
        assert len(exchanges) == (1 if fault == "external_write" else 0)


@pytest.mark.integration
def test_remote_token_question_redacts_generated_client_secret_command(
    configs, monkeypatch
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    with oauth_endpoint() as (endpoint, exchanges):
        question = begin(remotes, endpoint)
        token_question = remotes.answer(question, "false").question
        assert token_question.option.name == "config_token"
        assert token_question.option.secret and not token_question.option.help
        assert (
            not token_question.option.default
            and "fixture-client-secret" not in repr(token_question)
        )
        remotes.abort()
        assert original.read_bytes() == before and not exchanges


@pytest.mark.integration
def test_missing_unlock_credential_aborts_authorization_without_downgrade(
    configs, monkeypatch
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.ENCRYPTED,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    binding = service.verified_active()
    original = Path(binding.path)
    before = original.read_bytes()
    with oauth_endpoint() as (endpoint, exchanges):
        question = begin(remotes, endpoint)
        service.secrets.delete(binding.credential)
        with pytest.raises(OperationError):
            remotes.answer(question, "true")
        assert not exchanges and not service.repository.pending()
        assert original.read_bytes() == before
        assert (
            service.repository.active().observation.protection
            == ConfigProtectionMode.ENCRYPTED
        )


@pytest.mark.integration
def test_cancel_after_exchange_before_commit_preserves_original(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    finish = remotes.finish

    def cancelled_finish(setup):
        assert request_cancel(remotes)
        return finish(setup)

    monkeypatch.setattr(remotes, "finish", cancelled_finish)
    with oauth_endpoint() as (endpoint, exchanges):
        question = begin(remotes, endpoint)
        with pytest.raises(OperationError) as error:
            complete(remotes, question)
        assert error.value.issue == Issue.CANCELLED and len(exchanges) == 1
        assert original.read_bytes() == before and not service.repository.pending()
