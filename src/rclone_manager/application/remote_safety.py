"""Conservative wrapper detection and safe Phase 4 backend operation policy."""

import re
from urllib.parse import urlsplit

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import Provider

WRAPPERS = {
    "alias",
    "cache",
    "chunker",
    "combine",
    "compress",
    "crypt",
    "hasher",
    "union",
}


def independent(
    name: str, definitions: dict[str, dict[str, str]], providers: tuple[Provider, ...]
) -> None:
    """Unknown backends/relationship fields are uncertainty, never absence proof."""
    registry = {p.name: p for p in providers}
    for other, fields in definitions.items():
        backend = fields.get("type", "")
        provider = registry.get(backend)
        if other == name:
            if provider is None or provider.virtual is not False or backend in WRAPPERS:
                raise OperationError(Issue.REMOTE_DEPENDENCY)
            continue
        if provider is None:
            raise OperationError(Issue.REMOTE_DEPENDENCY)
        relationships = {
            key: value
            for key, value in fields.items()
            if key in {"remote", "remotes", "upstreams", "upstream"}
            or key.endswith(("_remote", "_remotes"))
        }
        if backend in WRAPPERS or provider.virtual is not False or relationships:
            # Phase 5 supplies full graph semantics. Even a wrapper apparently
            # pointing elsewhere may contain embedded remotes or future fields.
            raise OperationError(Issue.REMOTE_DEPENDENCY)
        if any(
            re.search(r"(?<![\w.+@-])" + re.escape(name) + r":", value, re.I)
            for value in fields.values()
        ):
            raise OperationError(Issue.REMOTE_DEPENDENCY)


def secure_options(
    provider: Provider, fields: dict[str, str], *, connection: bool = False
) -> None:
    """Never silently turn off certificate/host validation or execute commands."""
    if any(
        fields.get(key, "").lower() in {"true", "1", "yes"}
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
    if (
        provider.name == "ftp"
        and fields.get("tls") == fields.get("explicit_tls") == "true"
    ):
        raise OperationError(Issue.REMOTE_INPUT)


def setup_supported(provider: Provider) -> None:
    if provider.name == "crypt":
        raise OperationError(Issue.REMOTE_UNSUPPORTED)


def question_supported(state: str, key: str) -> None:
    # Browser auth must never be triggered by answering a generic continuation.
    if "oauth" in state.lower() or key in {
        "config_is_local",
        "config_token",
        "config_auth_type",
    }:
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
