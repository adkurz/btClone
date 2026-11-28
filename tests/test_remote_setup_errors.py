"""Only a recognized cause can cross from rclone setup responses to the UI."""

import json

import pytest

from btclone.domain.models import Issue
from btclone.domain.remotes import SetupFailureReason
from btclone.infrastructure.remote_setup_errors import setup_error, setup_response_error


@pytest.mark.parametrize(
    ("diagnostic", "reason"),
    [
        (
            "oauth2: authorization failed: access_denied",
            SetupFailureReason.AUTHORIZATION_DENIED,
        ),
        (
            "oauth2: cannot fetch token: 400 Bad Request",
            SetupFailureReason.TOKEN_EXCHANGE,
        ),
        (
            "listen tcp 127.0.0.1:53682: bind: address already in use",
            SetupFailureReason.PORT_IN_USE,
        ),
        ("dial tcp: lookup host: no such host", SetupFailureReason.DNS),
        ("some new provider response", None),
    ],
)
def test_rc_failure_carries_only_the_recognized_cause(diagnostic, reason):
    error = setup_response_error(
        bytearray(
            json.dumps(
                {
                    "error": diagnostic + " secret-canary",
                    "input": {"password": "secret-canary", "token": "no such host"},
                }
            ).encode()
        )
    )
    assert error.issue == Issue.REMOTE_SETUP and error.reason == reason
    assert "secret-canary" not in repr(error) + repr(vars(error))
    assert setup_error(diagnostic).reason == reason


@pytest.mark.parametrize(
    ("control", "provider", "cause"),
    [
        (500, 403, SetupFailureReason.PERMISSION),
        (401, None, None),
    ],
)
def test_provider_and_local_http_status_remain_distinct(control, provider, cause):
    failure = setup_response_error(
        bytearray(b'{"error":"private-canary: 403 Forbidden","status":503}'), control
    )
    assert failure.control_status == control and failure.provider_status == provider
    assert failure.reason == cause
    assert failure.issue == (Issue.REMOTE_SETUP if provider else Issue.RC)
    assert "canary" not in repr(vars(failure))


def test_malformed_body_and_echoed_request_are_not_diagnostics():
    assert setup_response_error(bytearray(b"{bad json")).reason is None
    assert (
        setup_response_error(
            bytearray(b'{"input":{"password":"access_denied"}}')
        ).reason
        is None
    )
