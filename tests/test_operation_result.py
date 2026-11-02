"""Outcome classification must not turn blocked workflows into successful Activity."""

from uuid import uuid4

import pytest

from btclone.application.login_mounts import LoginResult
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Assessment, Discovery, Issue
from btclone.domain.mounts import MountObservation
from btclone.domain.remotes import ConnectionResult, ConnectionState, Remote
from btclone.ui.operation_result import result_issue


@pytest.mark.parametrize(
    "state,expected",
    [
        (ConfigState.READY, Issue.NONE),
        (ConfigState.MISSING, Issue.NONE),
        (ConfigState.LOCKED, Issue.CONFIG_LOCKED),
        (ConfigState.INVALID, Issue.CONFIG_INVALID),
        (ConfigState.UNAVAILABLE, Issue.CONFIG_ACCESS),
        (ConfigState.CHANGED, Issue.CONFIG_CONFLICT),
        (ConfigState.RECOVERY, Issue.CONFIG_RECOVERY),
    ],
)
def test_configuration_outcome_retains_its_safe_activity_issue(state, expected):
    assert result_issue(ConfigView(None, state)) == expected


@pytest.mark.parametrize("state", list(ConnectionState))
def test_unsuccessful_connection_is_never_logged_as_success(state):
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "fixture", "webdav")
    expected = (
        Issue.NONE if state == ConnectionState.SUCCESS else Issue.REMOTE_CONNECTION
    )
    assert result_issue(ConnectionResult(remote, state, "")) == expected


@pytest.mark.parametrize("configuration_ready", [False, True])
def test_login_source_failure_takes_precedence_over_mount_fault(configuration_ready):
    state = ConfigState.READY if configuration_ready else ConfigState.CHANGED
    result = LoginResult(
        ConfigView(None, state),
        (
            MountObservation(str(uuid4())),
            MountObservation(str(uuid4()), issue=Issue.MOUNT_SPACE),
        ),
    )
    assert result_issue(result) == (
        Issue.MOUNT_SPACE if configuration_ready else Issue.CONFIG_CONFLICT
    )


def test_discovery_preserves_first_candidate_fault_and_reports_driver_fault():
    healthy = Assessment()
    driver = Assessment(issue=Issue.MOUNT_DEPENDENCY)
    first = Assessment(issue=Issue.VERSION)
    assert result_issue(Discovery((healthy, first), driver, None)) == Issue.VERSION
    assert result_issue(Discovery((healthy,), driver, None)) == Issue.MOUNT_DEPENDENCY
    assert result_issue(Discovery((healthy,), healthy, None)) == Issue.NONE
    assert result_issue(MountObservation(str(uuid4()), issue=Issue.RC)) == Issue.RC
    assert result_issue(Issue.CANCELLED) == Issue.CANCELLED
    assert result_issue(None) == Issue.NONE
