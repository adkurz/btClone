"""Safety decisions must match rclone's effective boolean interpretation."""

import pytest

from btclone.application.remote_safety import secure_options
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Provider

TRUE_VALUES = ("1", "t", "T", "TRUE", "true", "True")
FALSE_VALUES = ("0", "f", "F", "FALSE", "false", "False", "")
INVALID_VALUES = (
    "yes",
    "no",
    "on",
    "off",
    "tRuE",
    "fAlSe",
    " false",
    "false ",
    "false\n",
    "\0",
    "untrusted-private-value",
)
CRYPT_FLAGS = ("no_data_encryption", "pass_bad_blocks")


@pytest.mark.parametrize("value", TRUE_VALUES)
def test_crypt_true_spellings_are_delegated_to_rclone(value):
    secure_options(Provider("crypt", "", ()), {key: value for key in CRYPT_FLAGS})


@pytest.mark.parametrize("value", FALSE_VALUES)
def test_crypt_false_and_unset_spellings_remain_usable(value):
    secure_options(Provider("crypt", "", ()), {key: value for key in CRYPT_FLAGS})
    secure_options(Provider("crypt", "", ()), {})


@pytest.mark.parametrize("value", INVALID_VALUES)
def test_crypt_boolean_validity_is_delegated_to_rclone(value):
    secure_options(Provider("crypt", "", ()), {key: value for key in CRYPT_FLAGS})


@pytest.mark.parametrize(
    "key",
    ("no_check_certificate", "insecure", "skip_verify", "ask_password"),
)
def test_other_security_booleans_use_the_same_interpretation(key):
    for value in (*TRUE_VALUES, *INVALID_VALUES):
        with pytest.raises(OperationError) as error:
            secure_options(Provider("sftp", "", ()), {key: value})
        assert error.value.issue == Issue.REMOTE_INPUT
    for value in FALSE_VALUES:
        secure_options(Provider("sftp", "", ()), {key: value})


@pytest.mark.parametrize("value", (*TRUE_VALUES, *FALSE_VALUES, *INVALID_VALUES))
def test_sftp_host_key_pinning_is_delegated_to_rclone(value):
    fields = {"pin_host_key": value}
    secure_options(Provider("sftp", "", ()), fields)
    assert fields == {"pin_host_key": value}


@pytest.mark.parametrize("value", TRUE_VALUES)
def test_ftp_tls_combinations_are_delegated_to_rclone(value):
    secure_options(Provider("ftp", "", ()), {"tls": value, "explicit_tls": "t"})


@pytest.mark.parametrize("value", FALSE_VALUES)
def test_ftp_allows_one_tls_mode_for_every_false_spelling(value):
    for fields in (
        {"tls": value, "explicit_tls": "T"},
        {"tls": "t", "explicit_tls": value},
    ):
        secure_options(Provider("ftp", "", ()), fields)


@pytest.mark.parametrize("value", INVALID_VALUES)
def test_ftp_tls_validity_is_delegated_to_rclone(value):
    for fields in (
        {"tls": value, "explicit_tls": "false"},
        {"tls": "false", "explicit_tls": value},
    ):
        secure_options(Provider("ftp", "", ()), fields)
