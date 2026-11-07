"""Backend trust, command-execution and provider-question safety policy."""

from urllib.parse import urlsplit

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Provider


def validate_parameters(
    provider: Provider,
    parameters: dict[str, str],
    removed: tuple[str, ...],
    effective: dict[str, str],
    *,
    ask_all: bool,
) -> None:
    """Validate submitted and required options before opening a draft."""
    variant = effective.get("provider", provider.option("provider").default)
    options = {o.name: o for o in provider.options if o.applies_to(variant)}
    if (
        "type" in (set(parameters) | set(removed))
        or (set(parameters) | set(removed)) - options.keys()
        or set(parameters) & set(removed)
    ):
        raise OperationError(Issue.REMOTE_INPUT)
    for key, value in parameters.items():
        options[key].validate(value)
        if options[key].secret and not value:
            raise OperationError(Issue.REMOTE_INPUT)
    for o in options.values():
        if o.required and not ask_all and not effective.get(o.name, o.default):
            raise OperationError(Issue.REMOTE_INPUT)
    secure_options(provider, effective)


def _boolean(fields: dict[str, str], key: str) -> bool:
    """Match rclone's Go booleans; empty retains these flags' false default."""
    value = fields.get(key, "")
    if value in {"1", "t", "T", "TRUE", "true", "True"}:
        return True
    if value in {"", "0", "f", "F", "FALSE", "false", "False"}:
        return False
    # Do not echo untrusted configuration values, which may contain secrets.
    raise OperationError(Issue.REMOTE_INPUT)


def secure_options(
    provider: Provider, fields: dict[str, str], *, connection: bool = False
) -> None:
    """Never silently turn off certificate/host validation or execute commands."""
    if any(
        _boolean(fields, key)
        for key in (
            "no_check_certificate",
            "insecure",
            "skip_verify",
            "ask_password",
            "pin_host_key",
        )
    ):
        raise OperationError(Issue.REMOTE_INPUT)
    if any(fields.get(key) for key in ("password_command", "ssh", "server_command")):
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    for key in ("auth_url", "token_url"):
        if fields.get(key):
            parts = urlsplit(fields[key])
            if (
                parts.username
                or parts.password
                or parts.fragment
                or parts.scheme not in {"http", "https"}
                or not parts.hostname
                or (
                    parts.scheme == "http"
                    and parts.hostname not in {"127.0.0.1", "localhost", "::1"}
                )
            ):
                raise OperationError(Issue.REMOTE_INPUT)
    if provider.name == "sftp":
        if fields.get("known_hosts_file", "").lower() == "none":
            raise OperationError(Issue.REMOTE_INPUT)
        if connection and not (
            fields.get("known_hosts_file") or fields.get("host_keys")
        ):
            raise OperationError(Issue.REMOTE_INPUT)
    if provider.name == "webdav" and fields.get("url"):
        parts = urlsplit(fields["url"])
        if parts.username or parts.password or parts.scheme not in {"https", "http"}:
            raise OperationError(Issue.REMOTE_INPUT)
        if parts.scheme == "http" and parts.hostname not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            raise OperationError(Issue.REMOTE_INPUT)


def question_supported(state: str, key: str) -> None:
    # State is an opaque, bounded rclone continuation, never a browser URL.
    if not state or not key:
        raise OperationError(Issue.REMOTE_SETUP)
