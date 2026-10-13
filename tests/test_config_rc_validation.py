"""Untrusted RC replies and metadata never become configuration authority."""

import json

import httpx
import pytest

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_files import LIMIT
from rclone_manager.infrastructure.config_rc import ConfigController, metadata


@pytest.mark.integration
@pytest.mark.parametrize(
    "reply",
    [
        [],
        b"invalid JSON",
        {"a": 1},
        {"bad\nname": {}},
        {"a": {"type": 42}},
        {"a": {str(index): "fixture" for index in range(4097)}},
    ],
)
def test_malformed_reply_cannot_replace_binding_or_expose_fields(
    configs, monkeypatch, reply
):
    service, root = configs
    binding = (
        ConfigTransactions(service)
        .create(None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT)
        .binding
    )
    controller = ConfigController(
        service.context(binding), root / "runtime", service.cancel
    )
    controller.url = "http://127.0.0.1:1"
    original = httpx.Client
    payload = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=payload)
    )
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: original(transport=transport, **kwargs)
    )
    with pytest.raises(OperationError):
        controller.definitions()
    assert service.repository.active() == binding


@pytest.mark.integration
def test_rc_error_limits_and_cancellation_remain_safe_codes(configs, monkeypatch):
    service, root = configs
    binding = (
        ConfigTransactions(service)
        .create(None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT)
        .binding
    )
    controller = ConfigController(
        service.context(binding), root / "runtime", service.cancel
    )
    controller.url = "http://127.0.0.1:1"
    original = httpx.Client
    for status, content, issue in (
        (401, b"fixture secret response", Issue.RC),
        (200, b"x" * (LIMIT + 1), Issue.OUTPUT_LIMIT),
    ):
        transport = httpx.MockTransport(
            lambda request, status=status, content=content: httpx.Response(
                status, content=content
            )
        )
        monkeypatch.setattr(
            httpx,
            "Client",
            lambda transport=transport, **kwargs: original(
                transport=transport, **kwargs
            ),
        )
        with pytest.raises(OperationError) as failure:
            controller.call("config/dump", {})
        assert failure.value.issue == issue
        assert "fixture" not in str(failure.value)
    with pytest.raises(OperationError):
        controller.call("config/update", {"value": float("nan")})
    service.cancel.set()
    try:
        with pytest.raises(OperationError) as failure:
            controller.call("config/dump", {})
        assert failure.value.issue == Issue.CANCELLED
    finally:
        service.cancel.clear()
    assert service.repository.active() == binding
    assert (
        metadata({"local": {"type": "secret\nvalue", "token": "fixture-secret"}})[
            0
        ].backend
        == ""
    )
