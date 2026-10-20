"""Only equivalent settings and stable OAuth grants permit automatic live refresh."""

import json
from uuid import uuid4

import pytest

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    Observation,
)
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import OperationError


def token(**changes):
    return json.dumps(
        {
            "access_token": "access-canary",
            "refresh_token": "grant-canary",
            "expiry": "2026-10-20T20:00:00+00:00",
            "token_type": "Bearer",
            **changes,
        }
    )


@pytest.fixture
def live(workspace):
    path = str(workspace / "config.conf")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(workspace),
        Observation(
            path, path, "0" * 64, "original", ConfigProtectionMode.PLAINTEXT, True, True
        ),
    )
    definitions = {
        "wrapped": {
            "type": "crypt",
            "remote": "cloud:folder",
            "password": "crypt-canary",
        },
        "cloud": {"type": "dropbox", "token": token(), "client_id": "client-canary"},
        "unrelated": {"type": "local"},
    }
    return LiveConfiguration.capture(
        binding, definitions, ("wrapped", "cloud")
    ), definitions


def test_session_evidence_accepts_token_renewal_and_unrelated_edits(live):
    current, definitions = live
    definitions["cloud"]["token"] = token(
        access_token="renewed-canary", expiry="2026-10-21T00:00:00Z"
    )
    definitions["unrelated"]["type"] = "memory"
    current.require_compatible(definitions)
    assert "canary" not in repr(current)
    assert current.issue.value == "none"
    # The immutable launch binding is not rewritten by a compatibility check.
    assert current.binding.observation.identity == "original"


@pytest.mark.parametrize(
    "field,value",
    [
        ("refresh_token", "another-grant"),
        ("token_type", "another-type"),
        ("expiry", "invalid"),
        ("expiry", "2026-10-20T22:00:00"),
        ("access_token", ""),
        ("unknown_account", "another-account"),
    ],
)
def test_changed_authorization_or_malformed_renewal_requires_review(live, field, value):
    current, definitions = live
    definitions["cloud"]["token"] = token(**{field: value})
    with pytest.raises(OperationError, match="config_conflict"):
        current.require_compatible(definitions)


@pytest.mark.parametrize(
    "remote,field,value",
    [
        ("wrapped", "password", "different-key"),
        ("wrapped", "remote", "cloud:other"),
        ("cloud", "client_id", "different-client"),
        ("cloud", "type", "drive"),
        ("cloud", "unknown", "changed"),
    ],
)
def test_mounted_chain_options_and_keys_cannot_change(live, remote, field, value):
    current, definitions = live
    definitions[remote][field] = value
    with pytest.raises(OperationError, match="config_conflict"):
        current.require_compatible(definitions)


@pytest.mark.parametrize(
    "value",
    [
        "opaque",
        "[]",
        "{broken",
        "x" * 32769,
        '{"access_token":"a","refresh_token":"r","refresh_token":"s","expiry":"2026-10-20T20:00:00Z"}',
        '{"access_token":"a","refresh_token":"r","expiry":"2026-10-20T20:00:00Z","extra":NaN}',
        '{"access_token":"a","refresh_token":"r","expiry":42}',
    ],
    ids=["opaque", "list", "broken", "oversized", "duplicate", "nan", "numeric"],
)
def test_unknown_token_formats_require_exact_equality(live, value):
    current, definitions = live
    definitions["cloud"]["token"] = value
    captured = LiveConfiguration.capture(current.binding, definitions, current.names)
    captured.require_compatible(definitions)
    definitions["cloud"]["token"] = token()
    with pytest.raises(OperationError, match="config_conflict"):
        captured.require_compatible(definitions)


def test_missing_chain_cannot_match_and_new_sessions_have_distinct_evidence(live):
    current, definitions = live
    fresh = LiveConfiguration.capture(current.binding, definitions, current.names)
    assert current._signature != fresh._signature
    definitions.pop("cloud")
    with pytest.raises(OperationError, match="config_conflict"):
        current.require_compatible(definitions)
