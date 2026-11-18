"""Real connection tests must validate the complete contacted dependency path."""

import os
import shutil
import threading
from pathlib import Path

import pytest
import win32con
import win32file
from remote_servers import sftp
from test_crypt_remotes_integration import ready, selected

from btclone.application.remote_testing import test_connection as connection
from btclone.application.remote_trust import inspect_host_key
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_rc import ConfigController


def import_wrappers(service, remotes):
    """Simulate existing definitions, including unsupported wrapper semantics."""
    with remotes.controller(service.verified_active()).running() as rc:
        for name, backend, parameters in (
            ("alias", "alias", {"remote": "sshbase:/"}),
            ("chunks", "chunker", {"remote": "alias:"}),
            (
                "vault",
                "crypt",
                {"remote": "chunks:", "password": "Disposable-trust-test-key!"},
            ),
            ("unsafe", "union", {"upstreams": "sshbase:/ sshbase:/"}),
            ("nested-unsafe", "alias", {"remote": "unsafe:"}),
        ):
            result = rc.call(
                "config/create",
                {
                    "name": name,
                    "type": backend,
                    "parameters": parameters,
                    "opt": {"nonInteractive": True, "obscure": True},
                },
            )
            assert not result.get("State") and not result.get("Error")
    service.reload()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("trust", ["default", "none", "pin"])
def test_sftp_rclone_policy_and_unknown_wrapper_boundaries(
    configs, monkeypatch, mode, source, trust
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("safe", "local", {})
    contacted = threading.Event()
    with sftp(root, contacted=contacted) as (fields, _known):
        fields.pop("known_hosts_file")
        if trust == "none":
            fields["known_hosts_file"] = "none"
        elif trust == "pin":
            fields["pin_host_key"] = "true"
        remotes.begin("sshbase", "sftp", fields)
        import_wrappers(service, remotes)
        original = Path(service.repository.active().path)
        before = original.read_bytes()
        listing_calls = []
        real_call = ConfigController.call

        def call(rc, route, values):
            if route == "operations/list":
                listing_calls.append(values["fs"])
            return real_call(rc, route, values)

        monkeypatch.setattr(ConfigController, "call", call)
        for name, issue in (
            ("unsafe", Issue.REMOTE_DEPENDENCY),
            ("nested-unsafe", Issue.REMOTE_DEPENDENCY),
        ):
            with pytest.raises(OperationError) as blocked:
                connection(remotes, selected(remotes, name))
            assert blocked.value.issue == issue
        assert listing_calls == []
        assert not contacted.is_set()
        assert not (service.repository.directory / "remote-tests").exists()
        # Unrelated uncertainty does not prevent a verified independent listing.
        assert (
            connection(remotes, selected(remotes, "safe"), str(root)).state
            == ConnectionState.SUCCESS
        )
        assert listing_calls == [f"safe:{root}"]
        assert not contacted.is_set()
        for name in ("sshbase", "vault"):
            assert (
                connection(remotes, selected(remotes, name)).state
                == ConnectionState.SUCCESS
            )
        assert contacted.is_set()
        assert listing_calls == [f"safe:{root}", "sshbase:", "vault:"]
        assert original.read_bytes() != before
        assert "shell_type" in service.definitions(service.verified_active())["sshbase"]
        assert service.repository.active().observation.protection == mode


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_sftp_live_probe_reports_save_failure_and_preserves_old_artifacts(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    live = Path(service.repository.active().path)
    real_call = ConfigController.call
    snapshots = service.repository.directory / "remote-tests"
    legacy = snapshots / "old-run" / "test.conf.old123"
    legacy.parent.mkdir(parents=True)
    write_private(legacy, b"retain old backup")

    def call(rc, route, values):
        if route != "operations/list":
            return real_call(rc, route, values)
        assert Path(rc.context.binding.path) == live
        # SFTP's first connection saves its detected shell type. Denying DELETE
        # access lets rclone read the file but prevents it from replacing it.
        reader = win32file.CreateFile(
            str(live),
            win32con.GENERIC_READ,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
            None,
            win32con.OPEN_EXISTING,
            0,
            None,
        )
        try:
            return real_call(rc, route, values)
        finally:
            reader.Close()

    with sftp(root) as (fields, _known):
        remote = remotes.begin("sshbase", "sftp", fields).remotes[0]
        before = live.read_bytes()
        monkeypatch.setattr(ConfigController, "call", call)
        with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
            connection(remotes, remote)
    assert live.read_bytes() == before
    assert list(snapshots.glob("*/*")) == [legacy]
    assert legacy.read_bytes() == b"retain old backup"


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("trust", ["known_hosts", "host_keys"])
def test_verified_nested_sftp_survives_unrelated_unknown_wrapper(
    configs, monkeypatch, mode, trust
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    contacted = threading.Event()
    with sftp(root, contacted=contacted) as (fields, known):
        if trust == "host_keys":
            fields.pop("known_hosts_file")
            fields["host_keys"] = " ".join(known.read_text().split()[1:])
        remotes.begin("sshbase", "sftp", fields)
        import_wrappers(service, remotes)
        original = Path(service.repository.active().path)
        assert (
            connection(remotes, selected(remotes, "vault")).state
            == ConnectionState.SUCCESS
        )
        assert contacted.is_set()  # The real server observes the successful case.
        before = original.read_bytes()
        if trust == "known_hosts":
            known.write_text("", encoding="ascii")
        else:
            import paramiko

            other = paramiko.RSAKey.from_private_key_file(str(root / "client-key.pem"))
            remotes.begin(
                "sshbase",
                "sftp",
                {"host_keys": f"{other.get_name()} {other.get_base64()}"},
                selected(remotes, "sshbase"),
            )
            before = original.read_bytes()
        assert (
            connection(remotes, selected(remotes, "vault")).state
            == ConnectionState.TRUST
        )
        assert original.read_bytes() == before
        assert service.repository.active().observation.protection == mode


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("by_name", [False, True], ids=["absolute", "on-path"])
def test_connection_uses_configured_ssh_client(configs, monkeypatch, mode, by_name):
    ssh = shutil.which("ssh.exe")
    if ssh is None:
        pytest.skip("OpenSSH client is unavailable")
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    executable = f'"{Path(ssh).as_posix()}"'
    if by_name:
        monkeypatch.setenv("PATH", str(Path(ssh).parent), prepend=os.pathsep)
        # A same-named executable in the config cwd must not shadow PATH.
        (root / "ssh.exe").write_bytes(b"not an executable")
        executable = "ssh"
    contacted = threading.Event()
    with sftp(root, key_auth=True, contacted=contacted) as (fields, known):
        identity = root / "openssh-key.pem"
        write_private(identity, Path(fields["key_file"]).read_bytes())
        client_config = root / "openssh.conf"
        client_config.write_text(
            "Host fixture\n"
            f"    HostName {fields['host']}\n"
            f"    Port {fields['port']}\n"
            f"    User {fields['user']}\n"
            f'    IdentityFile "{identity.as_posix()}"\n'
            f'    UserKnownHostsFile "{known.as_posix()}"\n'
            "    GlobalKnownHostsFile none\n"
            "    StrictHostKeyChecking yes\n"
            "    BatchMode yes\n"
            "    IdentitiesOnly yes\n"
            "    IdentityAgent none\n",
            encoding="utf-8",
        )
        remotes.begin(
            "sshbase",
            "sftp",
            {
                "host": fields["host"],
                "ssh": f'{executable} -F "{client_config.as_posix()}" fixture',
                "shell_type": "none",
            },
        )
        import_wrappers(service, remotes)
        vault = selected(remotes, "vault")
        with pytest.raises(OperationError, match=Issue.REMOTE_UNSUPPORTED):
            inspect_host_key(remotes, vault)
        assert not contacted.is_set()
        for remote in (selected(remotes, "sshbase"), vault):
            contacted.clear()
            assert connection(remotes, remote).state == ConnectionState.SUCCESS
            assert contacted.is_set()

        known.write_text("", encoding="ascii")
        assert connection(remotes, vault).state != ConnectionState.SUCCESS
