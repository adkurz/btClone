"""Real connection tests must validate the complete contacted dependency path."""

import threading
from pathlib import Path

import pytest
import win32con
import win32file
from remote_servers import sftp
from test_crypt_remotes_integration import ready, selected

from btclone.application.remote_testing import test_connection as connection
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
        assert original.read_bytes() == before
        assert service.repository.active().observation.protection == mode
        assert not service.repository.pending()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("keep_foreign_files", [False, True])
def test_sftp_snapshot_cleans_empty_rclone_backups(
    configs, monkeypatch, mode, keep_foreign_files
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    live = Path(service.repository.active().path)
    real_call = ConfigController.call
    leftovers = {"test.conf.old123": b"retain nonempty backup", "unrelated": b""}
    placeholder_count = 0

    def call(rc, route, values):
        if route != "operations/list":
            return real_call(rc, route, values)
        nonlocal placeholder_count
        candidate = Path(rc.context.binding.path)
        # SFTP's first connection saves its detected shell type. Denying DELETE
        # access lets rclone read the snapshot but forces its backup rename to fail.
        reader = win32file.CreateFile(
            str(candidate),
            win32con.GENERIC_READ,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
            None,
            win32con.OPEN_EXISTING,
            0,
            None,
        )
        try:
            result = real_call(rc, route, values)
        finally:
            reader.Close()
        placeholder_count = sum(
            entry.stat().st_size == 0
            for entry in candidate.parent.glob("test.conf.old*")
        )
        if keep_foreign_files:
            for name, data in leftovers.items():
                write_private(candidate.with_name(name), data)
        return result

    with sftp(root) as (fields, _known):
        remote = remotes.begin("sshbase", "sftp", fields).remotes[0]
        before = live.read_bytes()
        monkeypatch.setattr(ConfigController, "call", call)
        if keep_foreign_files:
            with pytest.raises(OperationError) as failure:
                connection(remotes, remote)
            assert failure.value.issue == Issue.CLEANUP
        else:
            assert connection(remotes, remote).state == ConnectionState.SUCCESS
    assert placeholder_count > 0
    assert live.read_bytes() == before
    snapshots = service.repository.directory / "remote-tests"
    assert {file.name: file.read_bytes() for file in snapshots.glob("*/*")} == (
        leftovers if keep_foreign_files else {}
    )
    if not keep_foreign_files:
        assert not list(snapshots.iterdir())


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
        before = original.read_bytes()
        assert (
            connection(remotes, selected(remotes, "vault")).state
            == ConnectionState.SUCCESS
        )
        assert contacted.is_set()  # The real server observes the successful case.
        assert original.read_bytes() == before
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
def test_nested_external_ssh_command_is_rejected_before_listing(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    contacted = threading.Event()
    with sftp(root, contacted=contacted) as (fields, _known):
        remotes.begin("sshbase", "sftp", fields)
        import_wrappers(service, remotes)
        with remotes.controller(service.verified_active()).running() as rc:
            rc.call(
                "config/update",
                {
                    "name": "sshbase",
                    "parameters": {"ssh": "never-execute-trust-test-command"},
                    "opt": {"nonInteractive": True},
                },
            )
        service.reload()
        original = Path(service.repository.active().path)
        before = original.read_bytes()
        real_call = ConfigController.call

        def call(rc, route, values):
            assert route != "operations/list", "Unsafe command reached backend I/O"
            return real_call(rc, route, values)

        monkeypatch.setattr(ConfigController, "call", call)
        with pytest.raises(OperationError) as blocked:
            connection(remotes, selected(remotes, "vault"))
        assert blocked.value.issue == Issue.REMOTE_UNSUPPORTED
        assert not contacted.is_set()
        assert original.read_bytes() == before
