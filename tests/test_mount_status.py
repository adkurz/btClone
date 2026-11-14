"""Upload counters survive native cache-handle use, uncertainty and release."""

from dataclasses import replace
from threading import Event
from uuid import uuid4

import pytest
import win32con
import win32file
import wx
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_mount_boundaries import mount_service, profile

from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import MountObservation, MountState, WriteStatus
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_cache import cache_open_files
from btclone.infrastructure.mount_process import write_status
from btclone.infrastructure.paths import prepare_directory
from btclone.ui.mounts_panel import MountsPanel, detail_text, write_text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("cache_open", [False, True, None])
@pytest.mark.parametrize("counts", [(0, 0, 0, 0), (2, 3, 4, 5), (None,) * 4])
def test_handle_status_never_hides_upload_counters(language, cache_open, counts):
    _ = CatalogTranslation(language).gettext
    writes = WriteStatus(*counts, cache_open)
    observation = MountObservation(
        str(uuid4()), MountState.MOUNTED, pid=123, writes=writes
    )
    counters = write_text(
        replace(observation, writes=replace(writes, cache_open=False)), _
    )
    text = write_text(observation, _)
    assert text.startswith(counters)
    if cache_open is True:
        assert _("Cache still in use; waiting for handles to close.") in text
        assert _("Safe unmount cannot be confirmed yet.") not in text
    elif cache_open is None:
        assert _("Safe unmount cannot be confirmed yet.") in text
    else:
        assert text == counters
    assert writes.clear == (counts == (0, 0, 0, 0) and cache_open is False)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    "state,retained",
    [
        (MountState.STOPPED, False),
        (MountState.BLOCKED, True),
        (MountState.NEEDS_ACTION, True),
        (MountState.FAILED, True),
        (MountState.RECOVERING, True),
    ],
)
def test_inactive_profile_explains_when_upload_status_will_be_checked(
    language, state, retained
):
    _ = CatalogTranslation(language).gettext
    item = profile()
    observation = MountObservation(item.profile_id, state, retained=retained)
    text = write_text(observation, _)
    assert text == _("Upload status will be checked when mounting.")
    assert text in detail_text(item, observation, "disposable-cache", _)
    assert not observation.writes.clear
    # Live uncertainty and any measured counters must still remain visible.
    live = replace(observation, pid=123)
    assert _("Safe unmount cannot be confirmed yet.") in write_text(live, _)
    measured = replace(observation, writes=WriteStatus(2, 3, 4, 5))
    assert write_text(measured, _) == write_text(replace(measured, pid=123), _)


@pytest.mark.integration
def test_handle_release_clears_stop_block_on_next_inspection(configs):
    service, item, process = mount_service(configs)
    cached = process.cache / "cached"
    write_private(cached, b"disposable cached content")
    handle = win32file.CreateFile(
        str(cached), win32con.GENERIC_READ, 3, None, 3, 0, None
    )
    try:
        blocked = service.stop(item.profile_id, writers_closed=True)
        assert blocked.state == MountState.BLOCKED
        assert blocked.writes.cache_open is True and not blocked.writes.clear
        assert blocked.writes.queued == blocked.writes.uploading == 0
        assert "core/quit" not in [call.args[0] for call in process.call.call_args_list]
        process.dispose.assert_not_called()
    finally:
        handle.Close()
    recovered = service.inspect(item.profile_id)
    assert recovered.state == MountState.MOUNTED and recovered.writes.clear
    assert service.active() and cached.read_bytes() == b"disposable cached content"
    assert "Cache" not in write_text(recovered, lambda text: text)


@pytest.mark.parametrize(
    "late_state",
    [
        "queued",
        "unknown",
        "rc_failure",
        "active",
        "pending_queue",
        "missing_queue",
        "oversized_queue",
    ],
)
def test_counters_are_rechecked_after_a_clear_handle_probe(
    unit_configs, monkeypatch, late_state
):
    service, item, process = mount_service(unit_configs)
    original = process.call.side_effect
    probed = False

    def probe(root, **kwargs):
        nonlocal probed
        probed = True
        return False

    def call(route, values=None):
        if probed:
            if late_state == "rc_failure":
                raise OperationError(Issue.RC)
            if late_state == "unknown":
                return {}
            if late_state == "queued" and route == "vfs/stats":
                return {
                    "diskCache": {
                        "path": str(process.cache / "data"),
                        "pathMeta": str(process.cache / "metadata"),
                        "uploadsQueued": 1,
                        "uploadsInProgress": 0,
                        "erroredFiles": 0,
                    }
                }
            if late_state == "active" and route == "core/stats":
                return {"errors": 0, "transferring": [{}]}
            if route == "vfs/queue":
                if late_state == "pending_queue":
                    return {"queue": [{}]}
                if late_state == "missing_queue":
                    return {}
                if late_state == "oversized_queue":
                    raise OperationError(Issue.OUTPUT_LIMIT)
        return original(route, values)

    monkeypatch.setattr("btclone.application.mounts.cache_open_files", probe)
    process.call.side_effect = call
    observation = service.stop(item.profile_id, writers_closed=True)
    assert observation.state == MountState.BLOCKED and not observation.writes.clear
    assert service.active()
    routes = [call.args[0] for call in process.call.call_args_list]
    assert "core/quit" not in routes
    assert ("vfs/queue" in routes) == late_state.endswith("_queue")
    process.dispose.assert_not_called()
    if late_state == "queued":
        assert observation.writes.queued == 1
    if late_state == "active":
        assert observation.writes.active_transfers == 1


@pytest.mark.parametrize(
    "changed",
    [
        "unready",
        "new_error",
        "queued",
        "uploading",
        "active",
        "cache_error",
        "handles",
        "unknown_handles",
        "queue",
        "unknown_queue",
        "rc",
        "different_pid",
    ],
)
def test_acknowledgement_revalidates_live_write_evidence(
    unit_configs, monkeypatch, changed
):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    original = process.call.side_effect
    expected_pid = process.process.pid

    def call(route, values=None):
        if route == "core/stats":
            if changed == "rc":
                raise OperationError(Issue.RC)
            return {
                "errors": 2 if changed == "new_error" else 1,
                "transferring": [{}] if changed == "active" else [],
            }
        if route == "vfs/queue":
            if changed == "queue":
                return {"queue": [{}]}
            if changed == "unknown_queue":
                return {}
        data = original(route, values)
        if route == "vfs/stats":
            data["diskCache"].update(
                uploadsQueued=int(changed == "queued"),
                uploadsInProgress=int(changed == "uploading"),
                erroredFiles=int(changed == "cache_error"),
            )
        return data

    def probe(_path, *, entry_budget, **_kwargs):
        assert entry_budget is None
        if changed == "unknown_handles":
            return None
        return changed == "handles"

    monkeypatch.setattr("btclone.application.mounts.cache_open_files", probe)
    process.call.side_effect = call
    process.write_status.side_effect = lambda stats: write_status(
        stats, call("core/stats"), True, buffered=True
    )
    process.filesystem_ready.return_value = changed != "unready"
    if changed == "different_pid":
        process.process.pid += 1
    with pytest.raises(OperationError, match=Issue.MOUNT_WRITES):
        service.acknowledge_upload_errors(identity, pid=expected_pid, total=1)
    process.acknowledge_upload_errors.assert_not_called()
    assert service.active() and service.store.previous(identity)
    process.dispose.assert_not_called()


def test_cancelled_scan_keeps_mount_and_retained_cache(unit_configs, monkeypatch):
    service, item, process = mount_service(unit_configs)
    cached = process.cache / "cached"
    write_private(cached, b"retained write")
    retained = service.store.previous(item.profile_id)
    cancel = Event()
    original = win32file.CreateFile

    def opened(path, *args):
        handle = original(path, *args)
        if path == str(cached):
            cancel.set()
        return handle

    monkeypatch.setattr(win32file, "CreateFile", opened)
    with pytest.raises(OperationError, match="cancelled"):
        service.stop(item.profile_id, writers_closed=True, cancel=cancel)
    assert cancel.is_set()
    assert service.active()
    assert service.store.previous(item.profile_id) == retained
    assert cached.read_bytes() == b"retained write"
    assert "core/quit" not in [call.args[0] for call in process.call.call_args_list]
    process.dispose.assert_not_called()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_status_tracks_handles_without_losing_counters_or_focus(
    workspace, language
):
    prepare_directory(workspace)
    cached = workspace / "cached"
    write_private(cached, b"disposable content")
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = wx.Frame(None)
    translation = Translation(language)
    view = MountsPanel(frame, translation)
    item = profile()
    frame.Show()
    handle = None
    try:
        for index, expected in enumerate((False, True, None, False)):
            if expected is True:
                handle = win32file.CreateFile(
                    str(cached), win32con.GENERIC_READ, 3, None, 3, 0, None
                )
            elif handle is not None:
                handle.Close()
                handle = None
            observed = cache_open_files(
                workspace / "missing" if expected is None else workspace
            )
            assert observed is expected
            observation = MountObservation(
                item.profile_id,
                MountState.MOUNTED,
                pid=123,
                writes=WriteStatus(2, 3, 0, 1, observed),
            )
            view.render((item,), (observation,), {})
            if index == 0:
                view.table.Select(0)
                view.table.SetFocus()
            app.Yield()
            text = view.table.GetItemText(0, 5)
            assert text == write_text(observation, translation.gettext)
            assert all(str(number) in text for number in (2, 3, 0, 1))
            assert text in detail_text(
                item, observation, str(workspace), translation.gettext
            )
            assert view.selected() == item
            assert wx.Window.FindFocus() == view.table
        inactive = MountObservation(
            item.profile_id, MountState.NEEDS_ACTION, retained=True
        )
        view.render((item,), (inactive,), {})
        app.Yield()
        text = view.table.GetItemText(0, 5)
        assert text == translation.gettext(
            "Upload status will be checked when mounting."
        )
        assert text in detail_text(item, inactive, str(workspace), translation.gettext)
        assert view.selected() == item
        assert wx.Window.FindFocus() == view.table
        view.table.DeleteAllItems()
        view.render((item,), (inactive,), {})
        assert view.table.GetItemCount() == 1
        assert view.table.GetItemText(0, 5) == text
    finally:
        if handle is not None:
            handle.Close()
        frame.Destroy()
        app.Yield()
        app.Destroy()
