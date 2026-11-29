"""Localized explanations and copyable fields shared by rclone workflows."""

from collections.abc import Callable
from http import HTTPStatus

from btclone.domain.rclone_diagnostics import RcloneCause, valid_rclone_version
from btclone.domain.remotes import safe_backend


def cause_text(reason: RcloneCause, _: Callable[[str], str]) -> str:
    """Describe a recognized rclone cause."""
    return {
        RcloneCause.AUTHORIZATION_DENIED: _("The provider denied authorization."),
        RcloneCause.TOKEN_EXCHANGE: _("The provider's token exchange failed."),
        RcloneCause.AUTHENTICATION: _("The server rejected the credentials."),
        RcloneCause.PERMISSION: _("Access was denied."),
        RcloneCause.TLS: _("The TLS connection or certificate check failed."),
        RcloneCause.SSH_HOST_KEY: _("The SSH host key check failed."),
        RcloneCause.DNS: _("The server name could not be resolved."),
        RcloneCause.CONNECTION: _(
            "Rclone could not establish or maintain the connection."
        ),
        RcloneCause.TIMEOUT: _("Rclone's request timed out."),
        RcloneCause.PORT_IN_USE: _("The local authorization port is already in use."),
        RcloneCause.PATH: _(
            "A required file, directory or server resource was not found."
        ),
        RcloneCause.INVALID_OPTION: _(
            "Rclone rejected a backend or configuration option."
        ),
        RcloneCause.RATE_LIMIT: _(
            "The server rejected the request because its rate limit was reached."
        ),
        RcloneCause.SERVER_ERROR: _("The server reported an internal error."),
        RcloneCause.SERVICE_UNAVAILABLE: _("The server is currently unavailable."),
        RcloneCause.CONFIG_SAVE: _(
            "Rclone could not save the selected configuration file."
        ),
        RcloneCause.UNSUPPORTED: _("Rclone reported an unsupported operation."),
        RcloneCause.SPACE: _("Rclone reported insufficient disk space."),
        RcloneCause.WINFSP: _("Rclone could not find WinFsp."),
    }[reason]


def cause_guidance(reason: RcloneCause, _: Callable[[str], str]) -> str:
    """Suggest a check without assuming which endpoint or field caused the error."""
    match reason:
        case (
            RcloneCause.AUTHENTICATION
            | RcloneCause.AUTHORIZATION_DENIED
            | RcloneCause.TOKEN_EXCHANGE
        ):
            return _(
                "Check the account and credentials. If the remote uses browser authorization, sign in with the intended account."
            )
        case RcloneCause.PERMISSION:
            return _(
                "Check the account's permissions for the requested operation and directory."
            )
        case RcloneCause.SSH_HOST_KEY:
            return _("Verify the server's SSH host key through a trusted channel.")
        case RcloneCause.TLS:
            return _(
                "Check the server address and certificate, and verify the Windows date and time."
            )
        case RcloneCause.DNS | RcloneCause.CONNECTION:
            return _("Check the hostname, port and network or VPN connection.")
        case (
            RcloneCause.TIMEOUT
            | RcloneCause.SERVER_ERROR
            | RcloneCause.SERVICE_UNAVAILABLE
        ):
            return _("Check whether the service is responding, then retry.")
        case RcloneCause.RATE_LIMIT:
            return _("Wait for the provider's rate limit to reset before retrying.")
        case RcloneCause.PATH:
            return _("Check the configured directory and whether it is accessible.")
        case RcloneCause.INVALID_OPTION | RcloneCause.UNSUPPORTED:
            return _("Review the settings for the selected remote type and operation.")
        case RcloneCause.PORT_IN_USE:
            return _("Close the application using the required local port and retry.")
        case RcloneCause.CONFIG_SAVE:
            return _("Check that rclone can write to the selected configuration file.")
        case RcloneCause.SPACE:
            return _("Check the available space on the disk used by this operation.")
        case RcloneCause.WINFSP:
            return _("Open Tools > Installations and recheck WinFsp.")
    return ""


def diagnostic_fields(
    operation: str,
    step: str,
    code: str,
    _: Callable[[str], str],
    *,
    reason: str = "",
    backend: str = "",
    version: str = "",
    provider_status: int | None = None,
    control_status: int | None = None,
) -> list[str]:
    """Format only application-owned fields for display and clipboard use."""
    lines = [_("Reported cause: %(cause)s") % {"cause": reason}] if reason else []
    lines.extend(
        (
            _("Operation: %(operation)s") % {"operation": operation},
            _("Safe diagnostic code: %(code)s") % {"code": code},
        )
    )
    if backend := safe_backend(backend):
        lines.append(_("Backend: %(backend)s") % {"backend": backend})
    if valid_rclone_version(version):
        lines.append(_("rclone version: %(version)s") % {"version": version})
    if provider_status not in {None, HTTPStatus.INTERNAL_SERVER_ERROR}:
        lines.append(
            _("Reported provider status: HTTP %(status)s") % {"status": provider_status}
        )
    elif provider_status is None and control_status not in {
        None,
        HTTPStatus.INTERNAL_SERVER_ERROR,
    }:
        lines.append(
            _("Local rclone control status: HTTP %(status)s")
            % {"status": control_status}
        )
    lines.append(_("Step: %(step)s") % {"step": step})
    return lines
