"""Maintenance progress describes the whole transaction, including selection."""

import threading
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from btclone.application.dependency_maintenance import MaintenanceOffer
from btclone.domain.installation import (
    Dependency,
    InstallRecord,
    Offer,
    Progress,
    Stage,
)
from btclone.domain.models import Assessment, Issue, OperationError, Settings, State
from btclone.infrastructure.manifest import approved_artifacts
from btclone.ui.dependency_maintenance import MaintenanceController


@pytest.fixture
def ui_offer(tmp_path, monkeypatch):
    owner, service = MagicMock(), MagicMock()
    owner.busy = owner.closing = owner.background = False
    owner._ = lambda text: text
    old = Assessment(
        State.READY, path=str(tmp_path / "old.exe"), version="1.75.1", sha256="a" * 64
    )
    owner.selected = old
    owner.service.settings = Settings(selected=old)
    service.backend.cancel = threading.Event()
    owner.installations.active = False
    artifact = approved_artifacts()[Dependency.RCLONE]
    offer = MaintenanceOffer(
        InstallRecord(
            Dependency.RCLONE, old.version, old.path, "app_assisted", "b" * 64
        ),
        old,
        Offer(artifact, str(tmp_path / "new.exe")),
    )
    service.review.return_value = offer
    confirmation = MagicMock(return_value=True)
    monkeypatch.setattr("btclone.ui.dependency_maintenance.confirmation", confirmation)
    controller = MaintenanceController(owner, service)
    return owner, service, controller, offer, confirmation


def consent(ui_offer):
    owner, service, controller, offer, confirmation = ui_offer
    controller.review()
    review, show, _ = owner.submit.call_args.args
    show(review())
    return owner.submit.call_args


def test_declining_maintenance_does_not_open_progress_or_start_install(ui_offer):
    owner, service, controller, offer, confirmation = ui_offer
    confirmation.return_value = False
    consent(ui_offer)
    assert owner.submit.call_count == 1
    service.update.assert_not_called()
    owner.open_installations.assert_not_called()
    owner.installations.publish.assert_not_called()


def test_install_ready_is_not_selection_ready_and_completion_drains_progress(ui_offer):
    owner, service, controller, offer, confirmation = ui_offer
    actual = replace(
        offer.selected,
        path=offer.offer.destination,
        version=offer.offer.artifact.version,
    )

    def update(selected, publish):
        assert selected == offer
        publish(Progress(Dependency.RCLONE, Stage.READY))
        owner.service.settings = replace(owner.service.settings, selected=actual)
        return actual

    service.update.side_effect = update
    request = consent(ui_offer)
    owner.open_installations.assert_called_once()
    owner.view.buttons["cancel_install"].SetFocus.assert_called_once()
    work, completed, _ = request.args
    result = work()
    owner.selected_result.assert_not_called()
    owner.frame.set_installation_status.assert_not_called()
    assert all(
        call.args[0].stage == Stage.CHECKING
        for call in owner.installations.publish.call_args_list
    )
    completed(result)
    owner.selected_result.assert_called_once_with(actual)
    owner.installations.poll.assert_called_once()
    assert owner.installations.stage == Stage.READY and not owner.installations.active
    assert actual.version in owner.frame.set_installation_status.call_args.args[0]
    owner.view.rclone_list.SetFocus.assert_called_once()


@pytest.mark.parametrize(
    "error,stage",
    [
        (OperationError(Issue.CANCELLED), Stage.CANCELLED),
        (OperationError(Issue.VERSION), Stage.FAILED),
        (OperationError(Issue.OUTCOME_UNKNOWN), Stage.UNKNOWN),
        (OperationError(Issue.CLEANUP), Stage.UNKNOWN),
        (RuntimeError("injected programmer failure"), Stage.FAILED),
    ],
)
def test_maintenance_failures_replace_installer_ready_without_hiding_error(
    ui_offer, error, stage
):
    owner, service, controller, offer, confirmation = ui_offer

    def update(selected, publish):
        publish(Progress(Dependency.RCLONE, Stage.READY))
        raise error

    service.update.side_effect = update
    request = consent(ui_offer)
    with pytest.raises(type(error)) as captured:
        request.args[0]()
    assert captured.value is error
    assert owner.installations.publish.call_args.args[0].stage == stage
    request.kwargs["failed"](
        error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
    )
    assert owner.service.settings.selected == offer.selected
    assert not owner.installations.active
    owner.selected_result.assert_not_called()
    owner.frame.set_installation_status.assert_not_called()
    owner.view.rclone_list.SetFocus.assert_called_once()


def test_failed_journal_after_selection_displays_authoritative_preference(ui_offer):
    owner, service, controller, offer, confirmation = ui_offer
    request = consent(ui_offer)
    actual = replace(offer.selected, path=offer.offer.destination)
    owner.service.settings = replace(owner.service.settings, selected=actual)
    request.kwargs["failed"](Issue.STATE_STORAGE)
    owner.selected_result.assert_called_once_with(actual)


def test_progress_window_opens_only_after_worker_ownership(ui_offer):
    owner, service, controller, offer, confirmation = ui_offer

    def submit(work, complete, code, **kwargs):
        if code == "installation":
            owner.busy = True

    def open_progress():
        # A native Show can dispatch the installation timer. It must not
        # mistake the new operation for a completed (idle) installation.
        assert owner.busy

    owner.submit.side_effect = submit
    owner.open_installations.side_effect = open_progress
    consent(ui_offer)
