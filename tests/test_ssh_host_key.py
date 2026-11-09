"""Bounds and fail-closed routing for unauthenticated public-key retrieval."""

import logging
import sys
import threading
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import paramiko
import pytest
import win32pipe
from remote_servers import sftp

from btclone import ssh_host_key_helper
from btclone.application.remote_trust import inspect_host_key
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Option, Provider, Remote
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.ssh_host_key import retrieve


@pytest.fixture(scope="module")
def public_key():
    key = paramiko.RSAKey.generate(2048)
    return f"ssh-rsa {key.get_base64()}"


@pytest.fixture
def helper():
    original_level = logging.root.manager.disable
    try:
        yield ssh_host_key_helper
    finally:
        logging.disable(original_level)


@pytest.mark.integration
def test_helper_writes_only_public_key_without_authentication(
    workspace, monkeypatch, helper
):
    prepare_directory(workspace)
    authenticated = threading.Event()
    reader, writer = win32pipe.CreatePipe(None, 4096)
    try:
        monkeypatch.setattr(helper.win32api, "GetStdHandle", lambda _: writer)
        with sftp(workspace, authenticated=authenticated) as (fields, known):
            expected = b" ".join(known.read_bytes().split()[1:])
            assert helper.main([f"[{fields['host']}]", fields["port"]]) == 0
            assert not authenticated.is_set()
        assert win32pipe.PeekNamedPipe(reader, 4096)[0] == expected
    finally:
        writer.Close()
        reader.Close()


@pytest.mark.parametrize("fault", ["missing_arguments", "invalid_port", "oversize"])
def test_helper_rejects_invalid_input_and_oversized_keys(helper, monkeypatch, fault):
    output = Mock()
    monkeypatch.setattr(helper.win32file, "WriteFile", output)
    if fault == "missing_arguments":
        monkeypatch.setattr(sys, "argv", ["ssh_host_key_helper"])
        arguments = None
    elif fault == "invalid_port":
        arguments = ["localhost", "invalid"]
    else:
        transport = Mock()
        transport.get_remote_server_key.return_value = SimpleNamespace(
            get_name=lambda: "ssh-rsa", get_base64=lambda: "A" * 16384
        )
        monkeypatch.setattr(
            helper.socket, "create_connection", lambda *a, **kw: nullcontext()
        )
        monkeypatch.setattr(
            helper.paramiko, "Transport", lambda _: nullcontext(transport)
        )
        arguments = ["localhost", "2222"]
    assert helper.main(arguments) == 1
    output.assert_not_called()


@pytest.mark.parametrize("frozen", [False, True])
def test_retrieval_launch_is_scoped_and_validates_public_output(
    monkeypatch, public_key, frozen
):
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    probe = Mock(return_value=public_key.encode("ascii"))
    monkeypatch.setattr("btclone.infrastructure.ssh_host_key.run_probe", probe)
    cancel = threading.Event()
    assert retrieve("example.test", 2222, cancel) == public_key
    args, options = probe.call_args
    assert args[0].is_absolute()
    assert args[1] == (
        ("--ssh-host-key",) if frozen else ("-I", "-m", "btclone.ssh_host_key_helper")
    ) + ("example.test", "2222")
    assert args[2] is cancel
    assert options["timeout"] == 12 and options["output_limit"] == 16384


@pytest.mark.parametrize("output", [b"\xff", b"ssh-ed25519 invalid", b"secret=not-key"])
def test_retrieval_rejects_unstructured_helper_output(monkeypatch, output):
    monkeypatch.setattr(
        "btclone.infrastructure.ssh_host_key.run_probe", lambda *a, **kw: output
    )
    with pytest.raises(OperationError):
        retrieve("example.test", 22, threading.Event())


@pytest.mark.parametrize(
    "fault",
    [
        "command",
        "port",
        "malformed_port",
        "host",
        "metadata",
        "backend",
        "changed",
        "probe",
        "invalid_old_pins",
        "socks_proxy",
        "http_proxy",
    ],
)
def test_inspection_fails_closed_before_login_or_storage(
    monkeypatch, public_key, fault
):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "ssh", "sftp")
    fields = {"type": "sftp", "host": "example.test"}
    options = tuple(
        Option(name, "", default="22" if name == "port" else "")
        for name in ("host", "port", "host_keys", "known_hosts_file", "pin_host_key")
    )
    binding = SimpleNamespace(config_id=remote.config_id)
    service = SimpleNamespace(
        snapshot=Mock(return_value=(binding, {"ssh": fields}, (remote,))),
        selected=Mock(),
        registry=Mock(return_value=(Provider("sftp", "", options, virtual=False),)),
        service=SimpleNamespace(cancel=threading.Event()),
    )
    probe = Mock(return_value=public_key)
    monkeypatch.setattr("btclone.application.remote_trust.retrieve", probe)
    if fault == "command":
        fields["ssh"] = "must-never-run"
    elif fault == "port":
        fields["port"] = "70000"
    elif fault == "malformed_port":
        fields["port"] = "not a port"
    elif fault == "host":
        fields["host"] = "example.test\nsecret"
    elif fault == "metadata":
        service.registry.return_value = (Provider("sftp", "", (), virtual=False),)
    elif fault == "backend":
        fields["type"] = "local"
        service.registry.return_value = (Provider("local", "", (), virtual=False),)
    elif fault == "changed":
        service.snapshot.side_effect = [
            (binding, {"ssh": fields}, (remote,)),
            (SimpleNamespace(config_id="changed"), {}, ()),
        ]
    elif fault == "probe":
        probe.side_effect = OperationError(Issue.TIMEOUT)
    elif fault in {"socks_proxy", "http_proxy"}:
        fields[fault] = "proxy-credential-must-not-be-forwarded"
    else:
        fields["host_keys"] = "not a key"
        offer = inspect_host_key.__wrapped__(service, remote)
        assert offer.previous_fingerprints == () and offer.public_key == public_key
        return
    with pytest.raises(OperationError) as rejected:
        inspect_host_key.__wrapped__(service, remote)
    if fault == "malformed_port":
        assert rejected.value.issue == Issue.REMOTE_INPUT
    assert probe.call_count == (1 if fault in {"changed", "probe"} else 0)
