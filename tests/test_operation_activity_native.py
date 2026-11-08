"""Real config-scoped saves survive a logging fault on the native worker."""

import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import wx
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.activity import history
from btclone.infrastructure.transfer_store import TransferStore
from btclone.ui.messages import issue_text


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_real_transfer_save_delivers_success_and_retains_pending_activity(
    native_mount, monkeypatch
):
    state = native_mount
    owner, frame, app = state.owner, state.owner.frame, state.app
    service = state.read_on_worker(lambda: TransferService(state.config))
    binding = state.read_on_worker(state.config.verified_active)
    original = Path(binding.path).read_bytes()
    profile = TransferProfile.new(
        binding.config_id,
        "real log failure save",
        Endpoint(str(state.backend)),
        Endpoint(str(state.root / "output")),
    )
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
    app.Yield()
    frame.activity_text.SetFocus()
    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    real_info = owner.logger.info
    thread_ids, results, failures = [], [], []

    def fail_logging(message):
        thread_ids.append(threading.get_ident())
        raise OSError("private-transfer-log-canary")

    monkeypatch.setattr(owner.logger, "info", fail_logging)
    save = MagicMock(wraps=service.save)
    owner.submit(
        lambda: save(profile), results.append, "transfer", failed=failures.append
    )
    pump(app, lambda: bool(results) and not owner.busy)
    assert results == [None] and not failures and not state.errors
    pump(app, lambda: owner.activity_issue == Issue.ACTIVITY_STORAGE)
    warning = issue_text(Issue.ACTIVITY_STORAGE, owner._)
    assert warning in frame.activity_text.GetValue()
    assert wx.Window.FindFocus() == frame.activity_text
    assert state.read_on_worker(
        lambda: TransferStore(state.config.repository.directory).profiles()
    ) == (profile,)
    owner.desktop.reload_activity()
    pump(app, lambda: not owner.busy)
    assert warning in frame.activity_text.GetValue()
    assert any(event.code == "transfer" for event in owner.events)
    assert "canary" not in frame.activity_text.GetValue()
    monkeypatch.setattr(owner.logger, "info", real_info)
    clock[0] = 5
    pump(app, lambda: not owner.busy and owner.activity_issue == Issue.NONE)
    assert not failures and not state.errors
    persisted = []
    owner.submit(
        lambda: history(state.config.repository.directory),
        persisted.append,
        "desktop",
        background=True,
    )
    pump(app, lambda: bool(persisted) and not owner.busy)
    assert persisted[0] == tuple(owner.events)
    assert Path(binding.path).read_bytes() == original
    assert state.read_on_worker(state.config.verified_active) == binding
    assert wx.Window.FindFocus() == frame.activity_text
    assert thread_ids and threading.get_ident() not in thread_ids
    save.assert_called_once_with(profile)
