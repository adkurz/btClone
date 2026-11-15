"""Backend trust, command-execution and provider-question safety policy."""

from urllib.parse import urlsplit

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Provider, parse_rclone_boolean


def validate_parameters(
    provider: Provider,
    parameters: dict[str, str],
    removed: tuple[str, ...],
    effective: dict[str, str],
    *,
    ask_all: bool,
) -> None:
    """Validate submitted and required options before sending them to rclone."""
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


def secure_options(
    provider: Provider, fields: dict[str, str], *, allow_external_ssh: bool = False
) -> None:
    """Keep command/TLS boundaries; rclone owns SFTP host-key policy."""
    if any(
        parse_rclone_boolean(fields.get(key, "") or "false")
        for key in (
            "no_check_certificate",
            "insecure",
            "skip_verify",
            "ask_password",
        )
    ):
        raise OperationError(Issue.REMOTE_INPUT)
    if any(fields.get(key) for key in ("password_command", "server_command")) or (
        fields.get("ssh") and not (allow_external_ssh and provider.name == "sftp")
    ):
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
