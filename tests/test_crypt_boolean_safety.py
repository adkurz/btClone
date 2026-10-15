"""Real rclone imports/candidates must not bypass Crypt's safety policy."""

from pathlib import Path

import pytest
from test_phase5_remotes import ready, selected

from btclone.application.remote_testing import test_connection as connection
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.config_runtime import command


def create_vault(remotes, root):
    target = root / "content"
    target.mkdir()
    remotes.begin("base", "local", {})
    remotes.begin(
        "vault",
        "crypt",
        {"remote": f"base:{target}", "password": "Disposable-boolean-test-key!"},
        acknowledge_crypt=True,
    )
    return target


def update(remotes, service, fields):
    """Import an independent writer's values using authenticated real RC."""
    with remotes.controller(service.verified_active()).running() as rc:
        result = rc.call(
            "config/update",
            {"name": "vault", "parameters": fields, "opt": {"nonInteractive": True}},
        )
        assert not result.get("State") and not result.get("Error")
    service.reload()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_imported_crypt_booleans_block_edit_and_nested_test_before_side_effects(
    configs, monkeypatch, mode, source
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    target = create_vault(remotes, root)
    remotes.begin("wrapped", "alias", {"remote": "vault:"})
    original = Path(service.repository.active().path)
    initial = service.definitions(service.verified_active())
    real_call = ConfigController.call
    for key in ("no_data_encryption", "pass_bad_blocks"):
        for value in ("t", "invalid-private-value"):
            update(remotes, service, {key: value})
            before = original.read_bytes()
            files = set(service.repository.directory.rglob("*"))
            with monkeypatch.context() as patch:

                def call(rc, route, values):
                    assert route not in {
                        "operations/list",
                        "config/create",
                        "config/update",
                        "config/unset",
                    }, "Rejected input reached backend I/O or candidate mutation"
                    return real_call(rc, route, values)

                patch.setattr(ConfigController, "call", call)
                for name in ("vault", "wrapped"):
                    with pytest.raises(OperationError) as blocked:
                        connection(remotes, selected(remotes, name))
                    assert blocked.value.issue == Issue.REMOTE_INPUT
                with pytest.raises(OperationError) as blocked:
                    remotes.begin(
                        "vault",
                        "crypt",
                        {"description": "Unrelated edit"},
                        selected(remotes, "vault"),
                        acknowledge_crypt=True,
                    )
                assert blocked.value.issue == Issue.REMOTE_INPUT
            assert original.read_bytes() == before
            assert set(service.repository.directory.rglob("*")) == files
            assert not service.repository.pending() and remotes.setup is None
            assert not (service.repository.directory / "remote-tests").exists()
            assert not list(target.iterdir())
            update(remotes, service, {key: "f"})

    # Go's short false spelling must remain usable, with actual encrypted output.
    remotes.begin(
        "vault",
        "crypt",
        {"description": "Safe imported false values"},
        selected(remotes, "vault"),
        acknowledge_crypt=True,
    )
    assert (
        connection(remotes, selected(remotes, "wrapped")).state
        == ConnectionState.SUCCESS
    )
    plain = root / "plain.txt"
    content = b"Disposable Crypt boolean regression content.\n" * 20
    plain.write_bytes(content)
    context = service.context(service.verified_active())
    command(
        context,
        ("copyto", str(plain), "vault:file.txt", "--retries", "1"),
        service.cancel,
    )
    stored = list(target.iterdir())
    assert len(stored) == 1
    encrypted = stored[0].read_bytes()
    assert encrypted.startswith(b"RCLONE\0\0") and content not in encrypted
    assert command(context, ("cat", "vault:file.txt"), service.cancel) == content
    after = service.definitions(service.verified_active())
    assert after["vault"]["password"] == initial["vault"]["password"]
    assert after.get("unrelated") == initial.get("unrelated")
    assert service.repository.active().path == str(original)
    assert service.repository.active().observation.protection == mode


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_candidate_crypt_booleans_are_revalidated_before_publication(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    create_vault(remotes, root)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    real_call = ConfigController.call
    for key in ("no_data_encryption", "pass_bad_blocks"):
        for value in ("t", "invalid-private-value"):
            with monkeypatch.context() as patch:

                def call(rc, route, values, *, key=key, value=value):
                    result = real_call(rc, route, values)
                    if route == "config/update":
                        real_call(
                            rc,
                            "config/update",
                            {
                                "name": "vault",
                                "parameters": {key: value},
                                "opt": {"nonInteractive": True},
                            },
                        )
                    return result

                patch.setattr(ConfigController, "call", call)
                with pytest.raises(OperationError) as blocked:
                    remotes.begin(
                        "vault",
                        "crypt",
                        {"description": "Candidate edit"},
                        selected(remotes, "vault"),
                        acknowledge_crypt=True,
                    )
                assert blocked.value.issue == Issue.REMOTE_INPUT
            assert original.read_bytes() == before
            assert not service.repository.pending() and remotes.setup is None
            assert service.repository.active().observation.protection == mode


@pytest.mark.integration
def test_rclone_effective_boolean_spellings_against_real_crypt_content(
    configs, monkeypatch
):
    """The test-only unsafe cases prove the parser contract against actual bytes."""
    service, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    target = create_vault(remotes, root)
    plain = root / "oracle.txt"
    content = b"Disposable boolean parser oracle.\n" * 10
    plain.write_bytes(content)
    for value, unsafe in (
        *((value, True) for value in ("1", "t", "T", "TRUE", "true", "True")),
        *((value, False) for value in ("0", "f", "F", "FALSE", "false", "False", "")),
    ):
        update(remotes, service, {"no_data_encryption": value})
        # Bypass the application deliberately, using disposable files only.
        command(
            service.context(service.verified_active()),
            ("copyto", str(plain), "vault:oracle.txt", "--retries", "1"),
            service.cancel,
        )
        stored = list(target.iterdir())
        assert len(stored) == 1
        actual = stored[0].read_bytes()
        if unsafe:
            assert actual == content
        else:
            assert actual.startswith(b"RCLONE\0\0") and content not in actual
        stored[0].unlink()
    update(remotes, service, {"no_data_encryption": "invalid-private-value"})
    with pytest.raises(OperationError):
        command(
            service.context(service.verified_active()),
            ("copyto", str(plain), "vault:invalid.txt", "--retries", "1"),
            service.cancel,
        )
    assert not list(target.iterdir())
