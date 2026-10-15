"""Curated common field labels; unknown upstream help has explicit English fallback."""

from collections.abc import Callable

from btclone.domain.remotes import ConnectionState, Option


def option_label(option: Option, _: Callable[[str], str]) -> str:
    common = {
        "host": _("Server host"),
        "url": _("Server URL"),
        "user": _("Username"),
        "port": _("Port"),
        "pass": _("Password"),
        "password": _("Password"),
        "vendor": _("Provider variant"),
        "provider": _("Storage service"),
        "key_file": _("Private key file"),
        "key_pem": _("Private key (PEM)"),
        "key_file_pass": _("Private key passphrase"),
        "known_hosts_file": _("SSH known hosts file"),
        "host_keys": _("Pinned SSH host keys"),
        "tls": _("Implicit FTP over TLS"),
        "explicit_tls": _("Explicit FTP over TLS"),
        "remote": _("Underlying remote path"),
        "password2": _("Crypt salt"),
        "filename_encryption": _("Filename encryption"),
        "directory_name_encryption": _("Directory name encryption"),
        "description": _("Description"),
        "bearer_token": _("Bearer token"),
        "token": _("Authorization token"),
        "no_check_certificate": _("Disable certificate validation"),
        "client_id": _("OAuth client ID"),
        "client_secret": _("OAuth client secret"),
        "config_is_local": _("Use browser authorization"),
        "config_refresh_token": _("Replace existing authorization"),
        "config_token": _("Authorization token (private input)"),
        "config_verification_code": _("Authorization code (private input)"),
    }
    label = common.get(
        option.name, _("Upstream field (English): %(key)s") % {"key": option.name}
    )
    return label


def connection_status(state: ConnectionState, _: Callable[[str], str]) -> str:
    """Summarize the actual listing outcome without implying unsupported tests passed."""
    return {
        ConnectionState.SUCCESS: _("Successful"),
        ConnectionState.AUTHENTICATION: _("Failed: authentication/access"),
        ConnectionState.TRUST: _("Failed: server identity"),
        ConnectionState.UNSUPPORTED: _("Unsupported"),
        ConnectionState.NETWORK: _("Failed: network"),
        ConnectionState.PATH: _("Failed: directory"),
        ConnectionState.FAILED: _("Failed"),
    }[state]


def connection_text(state: ConnectionState, _: Callable[[str], str]) -> str:
    return {
        ConnectionState.SUCCESS: _(
            "Remote verified by a read-only directory listing. Empty directories are valid; capacity was not required."
        ),
        ConnectionState.AUTHENTICATION: _(
            "Authentication or access was rejected. Check backend credentials and permissions; no raw server error is displayed."
        ),
        ConnectionState.TRUST: _(
            "Server identity verification failed. Check the TLS certificate or trusted SSH host key; verification was not disabled."
        ),
        ConnectionState.UNSUPPORTED: _(
            "This backend does not support the requested directory listing. This is not evidence of failed authentication."
        ),
        ConnectionState.NETWORK: _(
            "The server could not be reached within the deadline. Check its address, port and network, then retry."
        ),
        ConnectionState.PATH: _(
            "The requested directory does not exist or is unavailable. Review the test path."
        ),
        ConnectionState.FAILED: _(
            "The directory test failed without a reliable error classification. Review backend settings; no credentials are included in diagnostics."
        ),
    }[state]


def security_help(_: Callable[[str], str]) -> str:
    return _(
        "WebDAV requires HTTPS except for local test servers. SFTP tests require a known hosts file or pinned host keys. FTP sends credentials without transport encryption unless TLS is selected. Certificate and SSH host checks are never disabled automatically. Crypt content protection follows its rclone options and is separate from configuration-file protection. Browser authorization is cancellable and saves tokens only after validation."
    )
