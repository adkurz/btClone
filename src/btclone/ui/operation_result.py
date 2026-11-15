"""Classify public worker outcomes without presentation or persistence side effects."""

from btclone.application.login_mounts import LoginResult
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Discovery, Issue
from btclone.domain.mounts import MountObservation
from btclone.domain.remotes import (
    ConnectionResult,
    ConnectionState,
    RemoteDraftCleanupFailure,
    SetupOutcome,
)


def result_issue(value: object) -> Issue:
    """Keep logging severity independent of GUI delivery and operation success."""
    if isinstance(value, Discovery):
        return next(
            (
                item.issue
                for item in (*value.candidates, value.winfsp)
                if item.issue != Issue.NONE
            ),
            Issue.NONE,
        )
    if isinstance(value, ConfigView):
        return {
            ConfigState.LOCKED: Issue.CONFIG_LOCKED,
            ConfigState.INVALID: Issue.CONFIG_INVALID,
            ConfigState.UNAVAILABLE: Issue.CONFIG_ACCESS,
            ConfigState.CHANGED: Issue.CONFIG_CONFLICT,
            ConfigState.RECOVERY: Issue.CONFIG_RECOVERY,
        }.get(value.state, Issue.NONE)
    if isinstance(value, ConnectionResult):
        return (
            Issue.NONE
            if value.state == ConnectionState.SUCCESS
            else Issue.REMOTE_CONNECTION
        )
    if isinstance(value, Issue):
        return value
    if isinstance(value, (RemoteDraftCleanupFailure, SetupOutcome)):
        return value.issue
    if isinstance(value, MountObservation):
        return value.issue
    if isinstance(value, LoginResult):
        if value.configuration.state != ConfigState.READY:
            return Issue.CONFIG_CONFLICT
        return next(
            (o.issue for o in value.observations if o.issue != Issue.NONE), Issue.NONE
        )
    return Issue.NONE
