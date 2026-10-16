"""Real rclone obscure compatibility and malformed stored-password handling."""

import base64

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.infrastructure.remote_password import password_value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not obscured",
        "=",
        "a",
        "a" * 524289,
        base64.urlsafe_b64encode(b"short").decode().rstrip("="),
    ],
    ids=["empty", "plaintext", "padding", "invalid-base64", "oversized", "short"],
)
def test_invalid_values_never_guess_a_plaintext_password(value):
    assert password_value(value) == ("" if not value else None)


@pytest.mark.integration
def test_real_rclone_password_values_preserve_unicode_and_empty(configs):
    service, _ = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT, None
    )
    binding = service.verified_active()
    remotes = RemoteService(service)
    with remotes.controller(binding).running() as rc:
        for clear in ("", "ascii", "Grüße-密码", "🔑", "e\u0301", "***", "x" * 65536):
            encoded = rc.call("core/obscure", {"clear": clear})["obscured"]
            assert password_value(encoded) == clear
            assert password_value(encoded + "=") is None
        oversized = rc.call("core/obscure", {"clear": "x" * 65537})["obscured"]
        assert password_value(oversized) is None
        for unsupported in ("nul\0value", "line\nbreak", "line\rbreak"):
            encoded = rc.call("core/obscure", {"clear": unsupported})["obscured"]
            assert password_value(encoded) is None
        # A bit flip in the first encrypted byte produces invalid UTF-8.
        encoded = rc.call("core/obscure", {"clear": "a"})["obscured"]
        raw = bytearray(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        raw[16] ^= ord("a") ^ 0xFF
        assert (
            password_value(base64.urlsafe_b64encode(raw).decode().rstrip("=")) is None
        )
