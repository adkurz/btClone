"""Readiness, streaming and cleanup failures never reveal child output or secrets."""

import tempfile
import threading
from contextlib import nullcontext
from types import SimpleNamespace

import httpx
import pytest
import pywintypes

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_rc as rc


def controller():
    context = SimpleNamespace(binding=SimpleNamespace(credential=None))
    return rc.ConfigController(context, None, threading.Event())


@pytest.mark.parametrize(
    "fault,issue",
    [
        ("missing", Issue.RC),
        ("cancel", Issue.CANCELLED),
        ("exited", Issue.RC),
        ("peek", Issue.RC),
        ("overflow", Issue.OUTPUT_LIMIT),
        ("timeout", Issue.TIMEOUT),
    ],
)
def test_failed_readiness_is_bounded_and_redacted(monkeypatch, fault, issue):
    target = controller()
    with tempfile.TemporaryFile() as stream:
        target.process = SimpleNamespace(
            stderr=stream, poll=lambda: 1 if fault == "exited" else None
        )
        if fault == "missing":
            target.process = None
        if fault == "cancel":
            target.cancel.set()
        if fault == "peek":

            def peek(*args):
                raise pywintypes.error(5, "PeekNamedPipe", "secret fixture text")

            monkeypatch.setattr(rc.win32pipe, "PeekNamedPipe", peek)
        elif fault == "overflow":
            monkeypatch.setattr(
                rc.win32pipe, "PeekNamedPipe", lambda *args: (b"", 65537, 0)
            )
            monkeypatch.setattr(rc.os, "read", lambda *args: b"x" * 65537)
        elif fault == "timeout":
            times = iter((0, 13))
            monkeypatch.setattr(rc.time, "monotonic", lambda: next(times))
        with pytest.raises(OperationError) as failure:
            target._ready()
        assert failure.value.issue == issue
        assert "secret" not in str(failure.value)
        assert target.url == ""


def test_stream_cancellation_transport_failure_and_input_bounds(monkeypatch):
    target = controller()
    target.url = "http://127.0.0.1:1"

    class Interrupted(httpx.SyncByteStream):
        def __iter__(self):
            target.cancel.set()
            yield b"secret response"

    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, stream=Interrupted())
    )
    with httpx.Client(transport=transport, trust_env=False) as client:
        monkeypatch.setattr(target, "_client", client)
        with pytest.raises(OperationError) as failure:
            target.call("config/dump", {})
    assert failure.value.issue == Issue.CANCELLED
    target.cancel.clear()
    transport = httpx.MockTransport(
        lambda request: (_ for _ in ()).throw(
            httpx.ConnectError("secret connection detail")
        )
    )
    with httpx.Client(transport=transport, trust_env=False) as client:
        monkeypatch.setattr(target, "_client", client)
        with pytest.raises(OperationError) as failure:
            target.call("config/dump", {})
        assert failure.value.issue == Issue.RC and "secret" not in str(failure.value)
        with pytest.raises(OperationError) as failure:
            target.call("config/create", {"secret": "x" * rc.LIMIT})
        assert failure.value.issue == Issue.OUTPUT_LIMIT
    monkeypatch.setattr(
        target, "call", lambda *args: {str(index): {} for index in range(4097)}
    )
    with pytest.raises(OperationError) as failure:
        target.definitions()
    assert failure.value.issue == Issue.CONFIG_INVALID


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["launch", "sharing", "cleanup"])
def test_launch_and_auth_cleanup_failure_preserve_exact_owned_evidence(
    configs, monkeypatch, fault
):
    service, root = configs
    from btclone.application.config_transactions import ConfigTransactions
    from btclone.domain.configuration import (
        ConfigProtectionMode,
        ConfigSourceMode,
    )

    binding = (
        ConfigTransactions(service)
        .create(None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT)
        .binding
    )
    target = rc.ConfigController(
        service.context(binding), root / "config-runtime", service.cancel
    )
    real_dispose = rc.dispose_leaf
    attempts = []

    def dispose(path, **kwargs):
        attempts.append(path)
        if fault == "cleanup" or fault == "sharing" and len(attempts) == 1:
            try:
                raise pywintypes.error(
                    32 if fault == "sharing" else 5, "Delete", "fixture"
                )
            except pywintypes.error as exc:
                raise OperationError(Issue.CLEANUP) from exc
        return real_dispose(path, **kwargs)

    monkeypatch.setattr(rc, "dispose_leaf", dispose)
    monkeypatch.setattr(
        rc, "verified_executable", lambda *args: nullcontext(root / "never-launch.exe")
    )
    monkeypatch.setattr(
        rc.subprocess,
        "Popen",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("untrusted child text")),
    )
    with pytest.raises(OperationError) as failure, target.running():
        pytest.fail("Failed launch must never yield readiness")
    assert failure.value.issue == (Issue.CLEANUP if fault == "cleanup" else Issue.RC)
    assert target.password == ""
    assert len(attempts) == (2 if fault == "sharing" else 1)
    assert bool(list((root / "config-runtime").glob("*.auth"))) == (fault == "cleanup")
