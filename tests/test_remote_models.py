"""Bounded dynamic metadata, typed inputs and conservative dependency policy."""

from dataclasses import replace
from uuid import uuid4

import pytest

from rclone_manager.application.remote_safety import (
    independent,
    question_supported,
    secure_options,
    setup_supported,
)
from rclone_manager.domain.models import OperationError
from rclone_manager.domain.remotes import Option, Provider, Remote, remote_name
from rclone_manager.infrastructure.provider_metadata import option, providers, text
from rclone_manager.infrastructure.remote_connection import connection_error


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


@pytest.mark.parametrize(
    "definitions",
    [
        {"target": {"type": "unknown"}},
        {"target": {"type": "crypt"}},
        {"target": {"type": "local"}, "other": {"type": "unknown"}},
        {
            "target": {"type": "local"},
            "other": {"type": "local", "remote": "elsewhere:"},
        },
        {
            "target": {"type": "local"},
            "other": {"type": "local", "unknown_field": "target:dir"},
        },
    ],
)
def test_unknown_relationships_block(definitions):
    with pytest.raises(OperationError):
        independent(
            "target",
            definitions,
            (
                Provider("local", "Local", (), virtual=False),
                Provider("crypt", "Crypt", (), virtual=True),
            ),
        )


def test_independent_and_setup_boundary():
    local = Provider("local", "Local", (), virtual=False)
    independent(
        "target", {"target": {"type": "local"}, "other": {"type": "local"}}, (local,)
    )
    setup_supported(local)
    question_supported("ordinary-state", "port")
    for state, key in [("", "ordinary"), ("state", "")]:
        with pytest.raises(OperationError):
            question_supported(state, key)
    setup_supported(Provider("crypt", "Crypt", ()))
    question_supported("*oauth", "config_is_local")
    with pytest.raises(OperationError):
        setup_supported(Provider("", "", ()))


@pytest.mark.parametrize(
    "backend,fields,connection",
    [
        ("ftp", {"no_check_certificate": "true"}, False),
        ("sftp", {"ssh": "evil.exe"}, False),
        ("sftp", {"known_hosts_file": "none"}, False),
        ("sftp", {}, True),
        ("webdav", {"url": "http://example.org"}, False),
        ("webdav", {"url": "https://user:secret@example.org"}, False),
        ("webdav", {"url": "file:///tmp"}, False),
        ("ftp", {"tls": "true", "explicit_tls": "true"}, False),
    ],
)
def test_secure_defaults(backend, fields, connection):
    with pytest.raises(OperationError):
        secure_options(Provider(backend, backend, ()), fields, connection=connection)


@pytest.mark.parametrize(
    "message,state",
    [
        ("certificate invalid", "trust"),
        ("530 wrong password", "authentication"),
        ("operation not supported", "unsupported"),
        ("404 not found", "path"),
        ("connection refused", "network"),
        ("secret unclassified failure", "failed"),
    ],
)
def test_sanitized_server_failures(message, state):
    import json

    error = connection_error(json.dumps({"error": message}).encode())
    assert error.state == state and message not in str(error)


@pytest.mark.parametrize("body", [b"bad json secret", b"[]", b'{"error":0}'])
def test_malformed_failure_is_unknown(body):
    assert connection_error(body).state == "failed"
