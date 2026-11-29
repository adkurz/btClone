"""Extract setup failures and preserve their wording for local display."""

from btclone.domain.models import Issue
from btclone.domain.remotes import RemoteSetupError
from btclone.infrastructure.rclone_diagnostics import (
    classify_rclone_failure,
    local_control_failure,
    rc_error_message,
)


def setup_error(
    message: object, *, control_status: int | None = None
) -> RemoteSetupError:
    """Classify the message independently of its display wording."""
    text = message if isinstance(message, str) else ""
    failure = classify_rclone_failure(text)
    return RemoteSetupError(
        failure.cause,
        provider_status=failure.provider_status,
        control_status=control_status,
        rclone_message=text,
    )


def setup_response_error(
    body: bytearray, control_status: int | None = None
) -> RemoteSetupError:
    """Extract the error field only. RC can echo request inputs elsewhere."""
    message = rc_error_message(body)
    # rclone also uses 400 for valid RC envelopes reporting invalid setup
    # parameters. Preserve that setup error and the separately labeled status.
    if control_status is not None and (
        not message.strip()
        or (control_status != 400 and local_control_failure(message, control_status))
    ):
        return RemoteSetupError(
            None, Issue.RC, control_status=control_status, rclone_message=message
        )
    return setup_error(message, control_status=control_status)
