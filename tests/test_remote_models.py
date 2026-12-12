"""Bounded dynamic metadata, typed inputs and conservative dependency policy."""

from dataclasses import replace
from uuid import uuid4

import pytest

from btclone.application.remote_safety import (
    question_supported,
    secure_options,
)
from btclone.domain.models import OperationError
from btclone.domain.remotes import Option, Provider, Remote, remote_name
from btclone.infrastructure.provider_metadata import option, providers, text
from btclone.infrastructure.remote_connection import connection_error


@pytest.mark.parametrize(
    "value", ["", "a", "-bad", " leading", "trailing ", "a:b", "a/b", "a\0b", "a" * 257]
)
def test_reject_names(value):
    with pytest.raises(OperationError):
        remote_name(value)


def test_valid_names_options_and_identities():
    assert remote_name("Größe +@_-1") == "Größe +@_-1"
    assert Option("key_pem", "").secret
    assert not Option("url", "").secret
    assert not Option("config_refresh_token", "", kind="bool").secret
    assert Option("config_refresh_token", "", kind="string").secret
    assert not Option("config_refresh_token", "", kind="bool", sensitive=True).secret
    assert not Option("future_account", "", sensitive=True).secret
    assert Option("future_answer", "", private_input=True).secret
    assert Option("future_answer", "", password=True).secret
    provider = Provider("local", "Local", (Option("port", "", "int"),))
    assert provider.option("port").kind == "int"
    assert provider.option("unknown").name == "unknown"
    identity = str(uuid4())
    remote = Remote(identity, identity, "a" * 64, "test", "local")
    with pytest.raises(ValueError):
        replace(remote, remote_id="bad")
    with pytest.raises(ValueError):
        replace(remote, revision="bad")
    for kind, value in [
        ("bool", "true"),
        ("uint8", "255"),
        ("int16", "-32768"),
        ("Duration", "1h30m"),
        ("Duration", "off"),
        ("SizeSuffix", "12MiB"),
        ("SizeSuffix", "off"),
        ("Tristate", "unset"),
        ("float64", "0.5"),
    ]:
        assert Option("value", "", kind).validate(value) == value


@pytest.mark.parametrize("name", ["ask_password", "prompt_for_token"])
def test_boolean_type_overrides_only_name_based_masking(name):
    field = option({"Name": name, "Type": "bool", "Default": False})
    assert not field.secret
    assert replace(field, password=True).secret
    assert replace(field, private_input=True).secret
    assert replace(field, kind="string").secret


@pytest.mark.parametrize(
    "field,value",
    [
        (Option("value", ""), "a\0b"),
        (Option("value", ""), "x" * 65537),
        (Option("value", "", required=True), ""),
        (Option("value", "", "bool"), "yes"),
        (Option("value", "", "int"), "1.1"),
        (Option("value", "", "uint8"), "-1"),
        (Option("value", "", "int8"), "128"),
        (Option("port", "", "string"), "bad"),
        (Option("port", "", "int"), "65536"),
        (Option("value", "", "Tristate"), "maybe"),
        (Option("value", "", "float64"), "nan"),
        (Option("value", "", "float64"), "bad"),
        (Option("value", "", "SizeSuffix"), "bad"),
        (Option("value", "", "Duration"), "bad"),
        (Option("value", "", exclusive=True, examples=(("allowed", "Help"),)), "bad"),
    ],
    ids=lambda value: type(value).__name__,
)
def test_invalid_typed_values(field, value):
    with pytest.raises(OperationError):
        field.validate(value)


def test_metadata_variants_and_fallback():
    fields = [
        {"Name": "password", "Default": False, "Provider": "first"},
        {"Name": "password", "Default": 1, "Provider": "second"},
    ]
    parsed = providers(
        {"providers": [{"Name": "google cloud storage", "Options": fields}]}
    )
    assert parsed[0].options[0].default == "false"
    assert parsed[0].options[1].default == "1"
    assert option(
        {"Name": "2fa", "Examples": [{"Value": "yes", "Help": "Yes"}]}
    ).examples == (("yes", "Yes"),)
    assert option({"Name": "hidden", "Hide": 2}).hidden
    assert text("ok") == "ok"


@pytest.mark.parametrize("hide", [2, 3])
def test_internal_option_does_not_block_the_provider_catalog(hide):
    icloud, alias = providers(
        {
            "providers": [
                {
                    "Name": "iclouddrive",
                    "Options": [
                        {"Name": "apple_id", "Sensitive": True},
                        {"Name": "cookies", "Hide": 3, "Sensitive": True},
                        {"Name": "_auth_session", "Hide": hide, "Sensitive": True},
                    ],
                },
                {"Name": "alias", "Options": [{"Name": "remote", "Required": True}]},
            ]
        }
    )
    assert tuple(field.name for field in icloud.options) == ("apple_id", "cookies")
    assert icloud.option("cookies").hidden
    assert alias.option("remote").required


@pytest.mark.parametrize(
    "field",
    [
        {"Name": "_internal"},
        {"Name": "_internal", "Hide": 1},
        {"Name": "_internal", "Hide": "3"},
        {"Name": "_bad/key", "Hide": 3},
        {"Name": "_" + "a" * 128, "Hide": 3},
    ],
)
def test_internal_option_exclusion_requires_valid_hidden_metadata(field):
    with pytest.raises(OperationError, match="remote_metadata"):
        providers({"providers": [{"Name": "local", "Options": [field]}]})


@pytest.mark.parametrize(
    "raw",
    [
        None,
        {"Name": "bad/key"},
        {"Name": "valid", "Examples": "bad"},
        {"Name": "valid", "Examples": [None]},
        {"Name": "valid", "Examples": [{}]},
        {"Name": "valid", "Default": {}},
        {"Name": "valid", "Hide": "bad"},
        {"Name": "valid", "Required": 1},
        {"Name": "valid", "Help": "\0"},
        {"Name": "valid", "Help": "a" * 32769},
        {"Name": "valid", "Examples": [{}] * 513},
    ],
)
def test_malformed_options(raw):
    with pytest.raises(OperationError):
        option(raw)


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"providers": []},
        {"providers": [None]},
        {"providers": [{"Name": "BAD"}]},
        {"providers": [{"Name": "local", "Options": "bad"}]},
        {"providers": [{"Name": "local", "Options": [{"Name": "field"}] * 513}]},
        {"providers": [{"Name": "local", "Options": [{"Name": "field"}] * 2}]},
        {"providers": [{"Name": "local", "Overview": "bad"}]},
        {"providers": [{"Name": "local", "Overview": {"Virtual": "no"}}]},
        {"providers": [{"Name": "local"}] * 2},
        {"providers": [{"Name": "local"}] * 513},
    ],
)
def test_malformed_providers(raw):
    with pytest.raises(OperationError):
        providers(raw)


def test_question_boundary():
    question_supported("ordinary-state", "port")
    for state, key in [("", "ordinary"), ("state", "")]:
        with pytest.raises(OperationError):
            question_supported(state, key)
    question_supported("*oauth", "config_is_local")


@pytest.mark.parametrize(
    "backend,fields",
    [
        ("ftp", {"no_check_certificate": "true"}),
        ("sftp", {"ssh": "evil.exe"}),
        ("webdav", {"url": "http://example.org"}),
        ("webdav", {"url": "https://user:secret@example.org"}),
        ("webdav", {"url": "file:///tmp"}),
    ],
)
def test_secure_defaults(backend, fields):
    with pytest.raises(OperationError):
        secure_options(Provider(backend, backend, ()), fields)


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"known_hosts_file": ""},
        {"known_hosts_file": "none"},
        {"known_hosts_file": "~/.ssh/known_hosts"},
        {"host_keys": "ssh-ed25519 public-key"},
    ],
)
def test_sftp_host_key_policy_is_delegated_to_rclone(fields):
    before = fields.copy()
    secure_options(Provider("sftp", "", ()), fields)
    assert fields == before


@pytest.mark.parametrize(
    ("message", "state", "status"),
    [
        ("certificate invalid", "tls", None),
        ("knownhosts: key mismatch", "trust", None),
        ("530 wrong password", "authentication", None),
        ("401 Unauthorized", "authentication", 401),
        ("couldn't list files: 401 Anmeldung verweigert", "authentication", 401),
        (
            "couldn't list files: Upstream said 403 Forbidden\nmore details: 401 Sign-in refused",
            "authentication",
            401,
        ),
        ("couldn't list files: 500 Internal Server Error", "failed", 500),
        (
            "error listing: SSH: Permission denied (keyboard-interactive)",
            "authentication",
            None,
        ),
        ("couldn't list files: LOGIN REFUSED", "authentication", None),
        ("provider message: 401 Unauthorized: 403 Forbidden", "permission", 403),
        ("operation error S3: status code: 403, RequestID: secret", "permission", 403),
        ("local path: permission denied", "permission", None),
        ("operation not supported", "unsupported", None),
        ("404 not found", "path", 404),
        ("connection refused", "network", None),
        ("dial tcp: lookup host: no such host", "dns", None),
        ("context deadline exceeded", "timeout", None),
        ("429 Too Many Requests", "rate_limit", 429),
        ("HTTP/1.1 503", "service_unavailable", 503),
        ("render failed at https://host/path/401?token=secret", "failed", None),
        ("secret unclassified failure", "failed", None),
    ],
)
def test_sanitized_server_failures(message, state, status):
    import json

    error = connection_error(
        json.dumps(
            {
                "error": message + " secret-canary",
                "input": {"path": "401 Unauthorized", "password": "secret-canary"},
                "status": 500,
            }
        ).encode(),
        500,
    )
    assert error.state == state
    assert error.provider_status == status and error.control_status == 500
    assert "secret-canary" not in repr(error) + repr(vars(error))


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (500, b"bad json secret"),
        (500, b"[]"),
        (500, b'{"error":0}'),
        (500, b'{"input":{"fs":"403 Forbidden"}}'),
        (401, b'{"error":"401 Unauthorized"}'),
        (403, b'{"error":"403 Forbidden"}'),
        (404, b"""{"error":"couldn't find method"}"""),
        (400, b'{"error":"failed to read input JSON"}'),
    ],
)
def test_local_control_errors_do_not_become_backend_errors(status, body):
    error = connection_error(body, status)
    assert error.state == "local_control"
    assert error.provider_status is None and error.control_status == status
