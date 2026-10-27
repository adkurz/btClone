"""Real native progress/cancellation wiring; archive safety is integrated separately."""

import threading
from unittest.mock import MagicMock

import pytest
import wx
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.dependency_maintenance import MaintenanceOffer
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.installation import (
    Dependency,
    InstallRecord,
    Offer,
    Progress,
    Stage,
)
from btclone.domain.models import Issue, Language, OperationError
from btclone.infrastructure.manifest import approved_artifacts
from btclone.ui.dependency_maintenance import MaintenanceController
from btclone.ui.installation_controller import InstallationController


@pytest.mark.native
@pytest.mark.parametrize(
    "source,mode,language",
    [
        (
            ConfigSourceMode.EXPLICIT_PATH,
            ConfigProtectionMode.PLAINTEXT,
            Language.ENGLISH,
        ),
        (
            ConfigSourceMode.MANAGED_PRIVATE,
            ConfigProtectionMode.ENCRYPTED,
            Language.GERMAN,
        ),
    ],
)
def test_maintenance_opens_visible_progress_and_cancels_on_real_worker(
    native_mount, monkeypatch
):
    state = native_mount
    owner = state.owner
    original = owner.service.settings
    old = original.selected
    assert old is not None
    cancel = threading.Event()
    gui_thread = threading.get_ident()
    observed = []
    service = MagicMock()
    service.backend.cancel = cancel
    artifact = approved_artifacts()[Dependency.RCLONE]
    service.review.return_value = MaintenanceOffer(
        InstallRecord(
            Dependency.RCLONE, old.version, old.path, "app_assisted", "a" * 64
        ),
        old,
        Offer(artifact, str(state.root / "candidate" / "rclone.exe")),
    )

    def update(offer, publish):
        assert threading.get_ident() != gui_thread
        publish(Progress(Dependency.RCLONE, Stage.DOWNLOADING, 0, None))
        assert cancel.wait(5), "Native download cancellation was not delivered"
        observed.append(True)
        raise OperationError(Issue.CANCELLED)

    service.update.side_effect = update
    owner.installations = InstallationController(owner, MagicMock(), cancel)
    owner.maintenance = MaintenanceController(owner, service)
    monkeypatch.setattr(
        "btclone.ui.dependency_maintenance.confirmation", lambda *args: True
    )
    button = owner.view.buttons["cancel_install"]
    try:
        owner.maintenance.review()
        pump(
            state.app,
            lambda: (
                owner.view.IsShown()
                and owner.installations.active
                and button.IsShown()
                and button.IsEnabled()
            ),
        )
        assert owner.busy and not cancel.is_set()
        assert button.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
        )
        pump(
            state.app,
            lambda: (
                state.errors == [Issue.CANCELLED]
                and owner.installations.stage == Stage.CANCELLED
            ),
        )
        assert observed == [True] and state.errors == [Issue.CANCELLED]
        assert owner.service.settings == original and owner.selected == old
        assert not owner.installations.active and not button.IsShown()
        expected = owner._(
            "Installation cancelled. Existing installations and preferences were preserved."
        )
        assert expected in owner.view.installation_status.text
        assert expected in owner.frame.installation_status.text
        assert wx.Window.FindFocus() == owner.view.rclone_list
    finally:
        cancel.set()
