"""Rclone owns Crypt semantics; btClone preserves data and requires consent."""

from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready, selected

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
    """Import independent changes through actual authenticated rclone RC."""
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
def test_imported_crypt_options_remain_usable_and_changes_require_consent(
    configs, monkeypatch, mode, source
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    target = create_vault(remotes, root)
    remotes.begin("wrapped", "alias", {"remote": "vault:"})
    update(remotes, service, {"no_data_encryption": "t", "pass_bad_blocks": "T"})
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    initial = service.definitions(service.verified_active())
    for name in ("vault", "wrapped"):
        assert (
            connection(remotes, selected(remotes, name)).state
            == ConnectionState.SUCCESS
        )
    assert original.read_bytes() == before
    # Keeping imported options does not require a new acknowledgement in the API.
    remotes.begin(
        "vault", "crypt", {"description": "Unrelated edit"}, selected(remotes, "vault")
    )
    after = service.definitions(service.verified_active())
    assert after["vault"] == {**initial["vault"], "description": "Unrelated edit"}
    assert after.get("unrelated") == initial.get("unrelated")
    plain = root / "plain.txt"
    content = b"Disposable explicitly selected Crypt behavior.\n" * 20
    plain.write_bytes(content)
    command(
        service.context(service.verified_active()),
        ("copyto", str(plain), "vault:chosen.txt", "--retries", "1"),
        service.cancel,
    )
    stored = list(target.iterdir())
    assert len(stored) == 1 and stored[0].read_bytes() == content
    for key in ("no_data_encryption", "pass_bad_blocks"):
        before = original.read_bytes()
        with pytest.raises(OperationError) as blocked:
            remotes.begin("vault", "crypt", {key: "false"}, selected(remotes, "vault"))
        assert blocked.value.issue == Issue.REMOTE_CRYPT_CONFIRM
        assert original.read_bytes() == before and not service.repository.pending()
        remotes.begin(
            "vault",
            "crypt",
            {key: "false"},
            selected(remotes, "vault"),
            acknowledge_crypt=True,
        )
    context = service.context(service.verified_active())
    command(
        context,
        ("copyto", str(plain), "vault:encrypted.txt", "--retries", "1"),
        service.cancel,
    )
    encrypted = [path for path in target.iterdir() if path != stored[0]]
    assert len(encrypted) == 1
    assert encrypted[0].read_bytes().startswith(b"RCLONE\0\0")
    assert command(context, ("cat", "vault:encrypted.txt"), service.cancel) == content
    assert stored[0].read_bytes() == content  # Existing content is never converted.
    after = service.definitions(service.verified_active())
    assert after["vault"]["password"] == initial["vault"]["password"]
    assert after.get("unrelated") == initial.get("unrelated")
    assert service.repository.active().path == str(original)
    assert service.repository.active().observation.protection == mode
    assert not service.repository.pending()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_invalid_imported_crypt_values_reach_rclone_and_return_redacted_failure(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    create_vault(remotes, root)
    real_call = ConfigController.call
    listings = []

    def call(rc, route, values):
        if route == "operations/list":
            listings.append(values["fs"])
        return real_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    for key in ("no_data_encryption", "pass_bad_blocks"):
        update(remotes, service, {key: "invalid-private-value"})
        original = Path(service.repository.active().path)
        before = original.read_bytes()
        result = connection(remotes, selected(remotes, "vault"))
        assert result.state == ConnectionState.FAILED
        assert "invalid-private-value" not in repr(result)
        assert original.read_bytes() == before
        update(remotes, service, {key: "false"})
    assert listings == ["vault:", "vault:"]
    assert service.repository.active().observation.protection == mode
    assert not service.repository.pending()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_candidate_risk_changes_need_consent_instead_of_a_backend_option_ban(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    create_vault(remotes, root)
    original = Path(service.repository.active().path)
    real_call = ConfigController.call
    for key in ("no_data_encryption", "pass_bad_blocks"):
        before = original.read_bytes()
        with monkeypatch.context() as patch:

            def call(rc, route, values, *, key=key):
                result = real_call(rc, route, values)
                if route == "config/update":
                    real_call(
                        rc,
                        "config/update",
                        {
                            "name": "vault",
                            "parameters": {key: "t"},
                            "opt": {"nonInteractive": True},
                        },
                    )
                return result

            patch.setattr(ConfigController, "call", call)
            with pytest.raises(OperationError) as blocked:
                remotes.begin(
                    "vault",
                    "crypt",
                    {"description": "Backend changes"},
                    selected(remotes, "vault"),
                )
            assert blocked.value.issue == Issue.REMOTE_CRYPT_CONFIRM
            assert original.read_bytes() == before and not service.repository.pending()
            remotes.begin(
                "vault",
                "crypt",
                {"description": "Backend changes"},
                selected(remotes, "vault"),
                acknowledge_crypt=True,
            )
        assert service.definitions(service.verified_active())["vault"][key] == "t"
        assert not service.repository.pending() and remotes.setup is None
        assert service.repository.active().observation.protection == mode


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_crypt_continuation_accepts_confirmed_risky_options(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs,
        mode,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    remotes.begin("base", "local", {})
    target = root / "continuation-content"
    target.mkdir()
    answers = {
        "remote": f"base:{target}",
        "password": "Disposable-continuation-key!",
        "no_data_encryption": "true",
        "pass_bad_blocks": "true",
    }
    result = remotes.begin(
        "questions",
        "crypt",
        {key: value for key, value in answers.items() if key in {"remote", "password"}},
        ask_all=True,
        acknowledge_crypt=True,
    )
    seen = set()
    for _ in range(50):
        if result.question is None:
            break
        option = result.question.option
        assert option.name not in seen, "Completed advanced rounds must not repeat"
        answer = (
            "true"
            if option.name == "config_fs_advanced"
            else answers.get(option.name, option.default)
        )
        seen.add(option.name)
        result = remotes.answer(result.question, answer)
    assert result.question is None
    assert {"no_data_encryption", "pass_bad_blocks"} <= seen
    fields = service.definitions(service.verified_active())["questions"]
    assert "config_fs_advanced" not in fields
    assert fields["no_data_encryption"] == fields["pass_bad_blocks"] == "true"
    assert (
        connection(remotes, selected(remotes, "questions")).state
        == ConnectionState.SUCCESS
    )


@pytest.mark.integration
def test_rclone_effective_boolean_spellings_against_real_crypt_content(
    configs, monkeypatch
):
    """The selected external rclone, rather than a manager parser, is authoritative."""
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
    for value, unencrypted in (
        *((value, True) for value in ("1", "t", "T", "TRUE", "true", "True")),
        *((value, False) for value in ("0", "f", "F", "FALSE", "false", "False", "")),
    ):
        update(remotes, service, {"no_data_encryption": value})
        command(
            service.context(service.verified_active()),
            ("copyto", str(plain), "vault:oracle.txt", "--retries", "1"),
            service.cancel,
        )
        stored = list(target.iterdir())
        assert len(stored) == 1
        actual = stored[0].read_bytes()
        assert (
            actual == content
            if unencrypted
            else actual.startswith(b"RCLONE\0\0") and content not in actual
        )
        stored[0].unlink()
    update(remotes, service, {"no_data_encryption": "invalid-private-value"})
    with pytest.raises(OperationError):
        command(
            service.context(service.verified_active()),
            ("copyto", str(plain), "vault:invalid.txt", "--retries", "1"),
            service.cancel,
        )
    assert not list(target.iterdir())
