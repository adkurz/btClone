"""OAuth response/ownership and crypt confirmation negative-path contracts."""

import threading
import time
from types import SimpleNamespace

import pytest

from btclone.application.remote_crypt import validate_crypt
from btclone.application.remote_oauth import commit_authorization, request_cancel
from btclone.application.remote_safety import secure_options
from btclone.application.remote_setup_state import setup_question
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Provider
from btclone.infrastructure import oauth_jobs


@pytest.mark.parametrize(
    "value",
    [
        None,
        "https://example.org/auth?state=x",
        "http://user:pass@127.0.0.1:53682/auth?state=" + "x" * 20,
        "http://127.0.0.1:bad/auth?state=x",
        "http://127.0.0.1:53682/auth?state=short",
        "http://127.0.0.1:53682/auth?state=" + "x" * 20 + "&token=secret",
        "http://127.0.0.1:53682/auth?state=x\n",
        "http://127.0.0.1:53682/auth?state=" + "x" * 4100,
    ],
    ids=range(8),
)
def test_browser_url_rejects_untrusted(value):
    with pytest.raises(OperationError):
        oauth_jobs.browser_url(value)


def test_browser_url_and_drain_boundaries(monkeypatch):
    url = "http://127.0.0.1:53682/auth?state=" + "x" * 30
    assert oauth_jobs.browser_url(url) == url
    with pytest.raises(OperationError):
        oauth_jobs.drain(SimpleNamespace(process=None), 0)
    rc = SimpleNamespace(
        process=SimpleNamespace(stderr=SimpleNamespace(fileno=lambda: 1))
    )
    monkeypatch.setattr(oauth_jobs.msvcrt, "get_osfhandle", lambda _: 1)
    monkeypatch.setattr(
        oauth_jobs.win32pipe, "PeekNamedPipe", lambda *args: (b"", 3, 0)
    )
    monkeypatch.setattr(oauth_jobs.os, "read", lambda *args: b"abc")
    assert oauth_jobs.drain(rc, 0) == 3
    with pytest.raises(OperationError) as exc:
        oauth_jobs.drain(rc, 1024 * 1024)
    assert exc.value.issue == Issue.OUTPUT_LIMIT
    monkeypatch.setattr(
        oauth_jobs.os,
        "read",
        lambda *args: (_ for _ in ()).throw(OSError("secret error")),
    )
    with pytest.raises(OperationError) as exc:
        oauth_jobs.drain(rc, 0)
    assert "secret" not in str(exc.value)


@pytest.mark.parametrize(
    "fault",
    [
        "job",
        "identity",
        "finished",
        "instance",
        "error",
        "output",
        "status",
        "cancel",
        "expiry",
        "stopped",
    ],
)
def test_async_job_faults(monkeypatch, fault):
    cancel = threading.Event()
    if fault == "cancel":
        cancel.set()
    calls = []

    def call(route, values):
        calls.append((route, values))
        if route == "config/update":
            return {"jobid": "bad" if fault == "job" else 1, "executeId": "owned"}
        if route == "job/status":
            result = {
                "id": 1,
                "executeId": "owned",
                "finished": True,
                "success": True,
                "error": "",
                "output": {},
            }
            if fault == "identity":
                result["id"] = 2
            if fault == "instance":
                result["executeId"] = "other"
            if fault == "finished":
                result["finished"] = "bad"
            if fault == "error":
                result["error"] = "never display token"
            if fault == "output":
                result["output"] = []
            if fault in {"status", "stopped"}:
                result["finished"] = False
            return result
        if route == "config/oauthstatus":
            if fault == "stopped":
                cancel.set()
                return {"status": "stopped"}
            return {"status": "invalid"}
        return {}

    rc = SimpleNamespace(call=call, cancel=threading.Event())
    monkeypatch.setattr(oauth_jobs, "drain", lambda rc, total: total)
    with pytest.raises(OperationError):
        oauth_jobs.authorization_job(
            rc,
            {"name": "account", "parameters": {}},
            cancel,
            0 if fault == "expiry" else time.monotonic() + 1,
            lambda _: None,
        )
    assert all(route != "config/unset" for route, _ in calls)


def test_crypt_confirmation_choices_and_existing_local_target():
    registry = (
        Provider("local", "", (), virtual=False),
        Provider("crypt", "", (), virtual=True),
    )
    definitions = {"base": {"type": "local"}}
    fields = {"remote": "base:content", "password": "protected"}
    with pytest.raises(OperationError) as error:
        validate_crypt("vault", fields, definitions, registry, set(fields), False)
    assert error.value.issue == Issue.REMOTE_CRYPT_CONFIRM
    with pytest.raises(OperationError):
        validate_crypt(
            "vault",
            {**fields, "remote": "C:\\local"},
            definitions,
            registry,
            set(fields),
            True,
        )
    # Backend validity belongs to rclone, not another manager allowlist.
    for backend_fields in (
        {"password": ""},
        {"filename_encryption": "future-value"},
        {"filename_encoding": "future-value"},
    ):
        validate_crypt(
            "vault",
            {**fields, **backend_fields},
            definitions,
            registry,
            set(fields),
            True,
        )
    existing = {
        "vault": {"type": "crypt", "remote": "C:\\existing", "password": "protected"}
    }
    validate_crypt("vault", existing["vault"], existing, registry, set(), False)


@pytest.mark.parametrize(
    "fields",
    [
        {"auth_url": "http://example.org/"},
        {"token_url": "https://user:password@example.org/"},
    ],
)
def test_unsafe_authorization_endpoints_remain_blocked(fields):
    with pytest.raises(OperationError):
        secure_options(Provider("crypt", "", ()), fields)


def test_cancel_and_commit_have_one_linearized_boundary():
    service = SimpleNamespace(
        auth_gate=threading.Lock(),
        auth_cancel=threading.Event(),
        auth_committing=threading.Event(),
    )
    assert request_cancel(service)
    with pytest.raises(OperationError) as error:
        commit_authorization(service)
    assert error.value.issue == Issue.CANCELLED and not service.auth_committing.is_set()
    service.auth_cancel.clear()
    commit_authorization(service)
    assert not request_cancel(service) and not service.auth_cancel.is_set()


def test_generated_token_metadata_cannot_expose_encoded_credentials():
    for key in ("config_token", "config_verification_code"):
        result = setup_question(
            {
                "Name": key,
                "Help": "private-generated-command",
                "Default": "private-generated-default",
                "Exclusive": True,
                "Examples": [{"Value": "private-example", "Help": "private-help"}],
            },
            True,
        )
        assert result.option.secret and result.retry
        assert result.option.private_input and not result.option.password
        assert (
            not result.option.help
            and not result.option.default
            and not result.option.examples
        )
        assert "private-" not in repr(result)
