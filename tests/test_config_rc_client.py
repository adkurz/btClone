"""A pooled transport belongs to exactly one bounded controller lifetime."""

import base64
import threading
from contextlib import nullcontext
from types import SimpleNamespace

import httpx
import pytest

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import RemoteSetupError, SetupFailureReason
from btclone.infrastructure import config_diagnostics
from btclone.infrastructure import config_rc as rc
from btclone.infrastructure.remote_connection import ConnectionFailure


@pytest.fixture
def lifetime(monkeypatch, tmp_path):
    events, clients, settings, requests = [], [], [], []
    context = SimpleNamespace(
        binding=SimpleNamespace(
            path=str(tmp_path / "fixture.conf"),
            credential=None,
            cwd=str(tmp_path),
            location_context=(),
        ),
        state_directory=str(tmp_path),
    )
    state = SimpleNamespace(fault="", target=None, status=200)
    original_client = httpx.Client

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            if state.fault == "cancel":
                state.target.cancel.set()
            yield b'{"ok":true}'
            if state.fault == "stream":
                raise httpx.ReadError("private fixture output")

        def close(self):
            events.append("response closed")

    def respond(request):
        requests.append(request)
        if state.status != 200 and request.url.path != "/core/version":
            return httpx.Response(
                state.status,
                content=b"private fixture response",
                headers={
                    "Location": "http://example.invalid/never-contact",
                    "Set-Cookie": "fixture=private",
                },
            )
        if request.url.path == "/config/dump":
            return httpx.Response(200, stream=Stream())
        return httpx.Response(
            200, json={"ok": True}, headers={"Set-Cookie": "fixture=private"}
        )

    class Transport(httpx.MockTransport):
        def close(self):
            events.append("client closed")
            if state.fault == "close":
                raise OSError("private fixture output")

    def client(**kwargs):
        settings.append(kwargs)
        if state.fault == "constructor":
            raise OSError("private fixture output")
        result = original_client(transport=Transport(respond), **kwargs)
        clients.append(result)
        return result

    def process(*args, **kwargs):
        child = SimpleNamespace(
            pid=123,
            stderr=SimpleNamespace(close=lambda: events.append("stderr closed")),
            poll=lambda: None,
            kill=lambda: events.append("process killed"),
            wait=lambda **kwargs: events.append("process waited"),
        )
        return child

    def ready(target):
        if state.fault == "readiness":
            raise OperationError(Issue.TIMEOUT)
        target.url = "http://127.0.0.1:12345"
        target.call("core/version", {})

    def dispose(*args, **kwargs):
        assert state.target._client is None
        assert state.target.password == state.target.url == ""
        events.append("auth disposed")
        if state.fault == "cleanup":
            raise OperationError(Issue.CLEANUP)

    monkeypatch.setattr(rc, "prepare_private_directory", lambda *args: None)
    monkeypatch.setattr(rc, "tracked", lambda *args: nullcontext())
    monkeypatch.setattr(rc, "dispose_leaf", dispose)
    monkeypatch.setattr(
        rc, "verified_executable", lambda *args: nullcontext(tmp_path / "rclone.exe")
    )
    monkeypatch.setattr(rc.subprocess, "Popen", process)
    monkeypatch.setattr(
        rc,
        "ProcessTree",
        lambda pid: SimpleNamespace(close=lambda: events.append("job closed")),
    )
    monkeypatch.setattr(rc.ConfigController, "_ready", ready)
    monkeypatch.setattr(config_diagnostics, "read_diagnostics", lambda process: b"")
    monkeypatch.setattr(rc.httpx, "Client", client)

    def controller():
        state.target = rc.ConfigController(context, tmp_path, threading.Event())
        return state.target

    return SimpleNamespace(
        controller=controller,
        events=events,
        clients=clients,
        settings=settings,
        requests=requests,
        state=state,
    )


def test_one_client_includes_readiness_without_cookie_or_auth_reuse(lifetime):
    target = lifetime.controller()
    password = target.password
    with pytest.raises(OperationError):
        target.call("core/version", {})
    with target.running():
        client = target._client
        assert client is lifetime.clients[0] and not client.is_closed
        for _ in range(3):
            assert target.call("core/version", {}) == {"ok": True}
            assert not client.cookies
        with pytest.raises(OperationError), target.running():
            pytest.fail("Nested entry must not replace an active controller")
        assert not client.is_closed
    assert len(lifetime.clients) == 1 and client.is_closed
    assert lifetime.events.index("client closed") < lifetime.events.index("job closed")
    assert target._client is None and target.url == target.password == ""
    assert len(lifetime.requests) == 4
    assert all("cookie" not in request.headers for request in lifetime.requests)
    expected = "Basic " + base64.b64encode(f"manager:{password}".encode()).decode()
    assert all(r.headers["authorization"] == expected for r in lifetime.requests)
    settings = lifetime.settings[0]
    assert settings["trust_env"] is settings["follow_redirects"] is False
    assert settings.get("verify", True) is True
    assert settings["timeout"].connect == 2 and settings["timeout"].read == 10
    assert settings["limits"].max_connections == 1
    assert settings["limits"].max_keepalive_connections == 1
    with pytest.raises(OperationError):
        target.call("core/version", {})
    with pytest.raises(OperationError), target.running():
        pytest.fail("An ended controller must not restart with its old client")
    second = lifetime.controller()
    with second.running():
        assert second._client is not client and second.password != password
    assert len(lifetime.clients) == 2 and all(c.is_closed for c in lifetime.clients)
    assert lifetime.settings[0]["auth"] != lifetime.settings[1]["auth"]


def test_picker_response_limit_does_not_change_other_requests(lifetime):
    target = lifetime.controller()
    with target.running():
        with pytest.raises(OperationError) as error:
            target.call("operations/list", {}, output_limit=1)
        assert error.value.issue == Issue.OUTPUT_LIMIT
        assert target.call("core/version", {}) == {"ok": True}


@pytest.mark.parametrize(
    "route", ["operations/list", "operations/mkdir", "operations/fsinfo"]
)
def test_directory_errors_drain_stderr_without_masking_the_response(
    lifetime, monkeypatch, route
):
    chunks = [b"private diagnostic\nERROR : Failed to save config after 10 attempts\n"]

    def read(process):
        return chunks.pop(0) if chunks else b""

    target = lifetime.controller()
    with target.running():
        lifetime.state.status = 404
        monkeypatch.setattr(config_diagnostics, "read_diagnostics", read)
        with pytest.raises(OperationError) as failure:
            target.call(route, {})
        if route == "operations/fsinfo":
            assert failure.value.issue == Issue.REMOTE_UNSUPPORTED
        else:
            assert isinstance(failure.value, ConnectionFailure)
            assert failure.value.control_status == 404
        assert not chunks
        lifetime.state.status = 200
        assert target.call(route, {}) == {"ok": True}


@pytest.mark.parametrize("overflow", [False, True])
def test_directory_diagnostics_drain_split_messages_even_past_limit(
    monkeypatch, overflow
):
    drained = threading.Event()
    chunks = iter(
        (b"private diagnostic\nERROR : Failed to sa", b"ve config after 10 attempts\n")
    )

    def read(process):
        chunk = next(chunks, b"")
        if not chunk:
            drained.set()
        return chunk

    if overflow:
        monkeypatch.setattr(config_diagnostics, "DIAGNOSTIC_LIMIT", 4)
    monkeypatch.setattr(config_diagnostics, "read_diagnostics", read)
    with (
        pytest.raises(OperationError) as failure,
        config_diagnostics.directory_diagnostics(object()),
    ):
        assert drained.wait(2)
    if overflow:
        assert failure.value.issue == Issue.OUTPUT_LIMIT
    else:
        assert isinstance(failure.value, RemoteSetupError)
        assert failure.value.reason == SetupFailureReason.CONFIG_SAVE
        assert "private" not in failure.value.rclone_message


def test_directory_pipe_failure_prevents_false_success(lifetime, monkeypatch):
    def broken(process):
        raise OSError("private diagnostic")

    target = lifetime.controller()
    with target.running():
        monkeypatch.setattr(config_diagnostics, "read_diagnostics", broken)
        with pytest.raises(OperationError) as failure:
            target.call("operations/list", {})
        assert failure.value.issue == Issue.RC
        assert "private" not in str(failure.value)


@pytest.mark.parametrize(
    "route,values,read_timeout",
    [
        ("config/create", {}, 20),
        ("config/update", {}, 20),
        ("config/password", {}, 20),
        ("config/delete", {}, 20),
        ("config/unset", {}, 20),
        ("operations/list", {}, 20),
        ("operations/mkdir", {}, 20),
        ("config/update", {"_async": True}, 10),
        ("config/dump", {}, 10),
        ("job/status", {}, 10),
    ],
)
def test_config_save_response_timeout_is_scoped(
    lifetime, monkeypatch, route, values, read_timeout
):
    target = lifetime.controller()
    with target.running():
        monkeypatch.setattr(rc, "drain_diagnostics", lambda target, total: total)
        target.call(route, values)
        assert lifetime.requests[-1].extensions["timeout"] == {
            "connect": 2,
            "read": read_timeout,
            "write": 10,
            "pool": 10,
        }


@pytest.mark.parametrize(
    "fault,issue",
    [
        ("constructor", Issue.RC),
        ("readiness", Issue.TIMEOUT),
        ("stream", Issue.RC),
        ("cancel", Issue.CANCELLED),
        ("close", Issue.RC),
        ("cleanup", Issue.CLEANUP),
    ],
)
def test_every_exit_drops_client_and_auth_before_owned_cleanup(lifetime, fault, issue):
    target = lifetime.controller()
    lifetime.state.fault = fault
    with pytest.raises(OperationError) as failure, target.running():
        target.call("config/dump", {})
    assert failure.value.issue == issue and "private" not in str(failure.value)
    assert target._client is None and target.url == target.password == ""
    assert all(c.is_closed and not c.cookies for c in lifetime.clients)
    assert "process waited" in lifetime.events and "auth disposed" in lifetime.events
    if lifetime.clients:
        assert lifetime.events.index("client closed") < lifetime.events.index(
            "job closed"
        )
    if fault in {"stream", "cancel"}:
        assert lifetime.events.index("response closed") < lifetime.events.index(
            "client closed"
        )


def test_caller_failure_still_closes_the_owned_client(lifetime):
    target = lifetime.controller()
    with pytest.raises(ValueError, match="caller fixture"), target.running():
        raise ValueError("caller fixture")
    assert lifetime.clients[0].is_closed
    assert target._client is None and target.url == target.password == ""
    assert "auth disposed" in lifetime.events


@pytest.mark.parametrize(
    "route,status,issue",
    [
        ("config/dump", 302, Issue.RC),
        ("config/dump", 401, Issue.RC),
        ("config/providers", 500, Issue.REMOTE_METADATA),
        ("config/create", 500, Issue.RC),
        ("core/obscure", 404, Issue.REMOTE_UNSUPPORTED),
    ],
)
def test_pooled_errors_keep_classification_without_redirect_retry_or_cookies(
    lifetime, route, status, issue
):
    target = lifetime.controller()
    with target.running():
        lifetime.state.status = status
        with pytest.raises(OperationError) as failure:
            target.call(route, {})
        assert failure.value.issue == issue and "private" not in str(failure.value)
        assert not lifetime.clients[0].cookies
        assert len(lifetime.requests) == 2
        assert target.call("core/version", {}) == {"ok": True}
        assert len(lifetime.clients) == 1 and len(lifetime.requests) == 3
        assert all(r.url.host == "127.0.0.1" for r in lifetime.requests)
        assert all("cookie" not in r.headers for r in lifetime.requests)


@pytest.mark.integration
@pytest.mark.parametrize("encrypted", [False, True])
def test_real_controller_owns_one_client_and_releases_it(
    configs, monkeypatch, encrypted
):
    from btclone.application.config_transactions import ConfigTransactions
    from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode

    service, root = configs
    mode = (
        ConfigProtectionMode.ENCRYPTED if encrypted else ConfigProtectionMode.PLAINTEXT
    )
    binding = (
        ConfigTransactions(service)
        .create(
            None,
            ConfigSourceMode.MANAGED_PRIVATE,
            mode,
            "Disposable-client-fixture-123!" if encrypted else None,
        )
        .binding
    )
    if not encrypted:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext accessed keyring"),
        )
    clients = []
    original = httpx.Client

    def client(**kwargs):
        result = original(**kwargs)
        clients.append(result)
        return result

    monkeypatch.setattr(rc.httpx, "Client", client)
    target = rc.ConfigController(
        service.context(binding), root / "config-runtime", service.cancel
    )
    with target.running():
        for _ in range(4):
            assert target.definitions() == {}
        assert len(clients) == 1 and target._client is clients[0]
        assert not clients[0].is_closed
    assert clients[0].is_closed and target._client is None
    assert target.password == target.url == ""
    assert not list((root / "config-runtime").glob("*.auth"))
