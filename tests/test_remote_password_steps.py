"""Real password continuation must produce usable rclone credentials."""

from pathlib import Path

import pytest
from remote_servers import PASSWORD, ftp
from test_crypt_remotes_integration import ready, selected

from btclone.application.remote_testing import test_connection as connection
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import OperationError
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_rc import ConfigController


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_all_step_password_is_obscured_over_rc_and_authenticates(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    with ftp(root) as fields:
        password = fields.pop("pass")
        result = remotes.begin("questions", "ftp", fields, ask_all=True)
        answered_password = False
        for _ in range(50):
            if result.question is None:
                break
            question = result.question
            if question.option.name == "pass":
                assert question.option.password and question.option.secret
                answer = password
                answered_password = True
            else:
                answer = question.option.default
            result = remotes.answer(question, answer)
        assert result.question is None and answered_password
        stored = service.definitions(service.verified_active())["questions"]
        assert stored["pass"] != PASSWORD
        assert (
            connection(remotes, selected(remotes, "questions")).state
            == ConnectionState.SUCCESS
        )
        assert service.repository.active().observation.protection == mode


@pytest.mark.integration
@pytest.mark.parametrize("encoded", ["", None])
def test_failed_password_encoding_preserves_the_partial_definition(
    configs, monkeypatch, encoded
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    original = Path(service.repository.active().path)
    initial = original.read_bytes()
    result = remotes.begin(
        "questions",
        "ftp",
        {"host": "127.0.0.1", "port": "1", "user": "fixture"},
        ask_all=True,
    )
    assert result.question.option.name == "pass"
    partial = original.read_bytes()
    assert partial != initial
    definition = service.definitions(service.verified_active())["questions"]
    assert definition["type"] == "ftp" and "pass" not in definition
    call = ConfigController.call

    def faulty(rc, route, values):
        return (
            {"obscured": encoded}
            if route == "core/obscure"
            else call(rc, route, values)
        )

    monkeypatch.setattr(ConfigController, "call", faulty)
    with pytest.raises(OperationError):
        remotes.answer(result.question, "private-plaintext-input")
    assert remotes.setup is None
    assert original.read_bytes() == partial
    assert service.definitions(service.verified_active())["questions"] == definition
