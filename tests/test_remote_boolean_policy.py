"""Check local safety flags and preserve backend options for rclone."""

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


@pytest.mark.parametrize(
    "backend,options",
    [
        ("crypt", {}),
        ("crypt", {"no_data_encryption": "t", "pass_bad_blocks": "1"}),
        ("crypt", {"no_data_encryption": "0", "pass_bad_blocks": "false"}),
        ("crypt", {"no_data_encryption": "yes", "pass_bad_blocks": "off"}),
        ("sftp", {"pin_host_key": "T"}),
        ("sftp", {"pin_host_key": "0"}),
        ("sftp", {"pin_host_key": "yes"}),
        ("ftp", {"tls": "true", "explicit_tls": "t"}),
        ("ftp", {"tls": "false", "explicit_tls": "T"}),
        ("ftp", {"tls": "t", "explicit_tls": "0"}),
        ("ftp", {"tls": "yes", "explicit_tls": "false"}),
        ("ftp", {"tls": "false", "explicit_tls": "off"}),
    ],
)
def test_backend_boolean_options_remain_unchanged_for_rclone(backend, options):
    fields = options.copy()
    secure_options(Provider(backend, "", ()), fields)
    assert fields == options


@pytest.mark.parametrize(
    "key",
    ("no_check_certificate", "insecure", "skip_verify", "ask_password"),
)
def test_local_safety_flags_reject_true_and_invalid_values(key):
    for value in (*TRUE_VALUES, *INVALID_VALUES):
        with pytest.raises(OperationError) as error:
            secure_options(Provider("sftp", "", ()), {key: value})
        assert error.value.issue == Issue.REMOTE_INPUT
    for value in FALSE_VALUES:
        secure_options(Provider("sftp", "", ()), {key: value})
