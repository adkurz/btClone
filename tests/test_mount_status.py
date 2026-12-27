"""Upload counters survive native cache-handle use, uncertainty and release."""

from dataclasses import replace
from threading import Event
from uuid import uuid4

import pytest
import win32con
import win32file
import wx
from catalog_helpers import LANGUAGES, CatalogTranslation, localize_expected
from test_mount_boundaries import mount_service, profile

from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.mounts import (
    MountObservation,
    MountState,
    UploadProgress,
    UploadRetry,
    WriteStatus,
)
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_cache import cache_open_files
from btclone.infrastructure.mount_uploads import MountUploads
from btclone.infrastructure.paths import prepare_directory
from btclone.ui.mounts_panel import MountsPanel, detail_text, upload_text, write_text
from btclone.ui.tray import tooltip_text


@pytest.mark.parametrize("language,decimal", [("en", "."), ("de", ",")])
def test_tray_combines_live_uploads_and_omits_inapplicable_status(language, decimal):
    translation = Translation(language)
    _ = translation.gettext
    version = "2.3.4rc2"
    first = MountObservation("first", MountState.MOUNTED, pid=123, ready=True)
    second = replace(first, profile_id="second", pid=456)
    queued = WriteStatus(queued=1, uploading=0, progress=UploadProgress(1, 0, 10))
    idle = tooltip_text(
        (
            replace(first, writes=queued),
            replace(second, writes=WriteStatus(active_transfers=1)),
            MountObservation("stopped", writes=WriteStatus(uploading=1)),
        ),
        translation,
        version,
    )
    assert len(idle.splitlines()) == 1
    assert idle.startswith(f"btClone {version} – ")
    assert idle.endswith("2")

    uploading = replace(
        first,
        writes=WriteStatus(
            uploading=1, progress=UploadProgress(1, 50, 100, bytes_per_second=500)
        ),
    )
    streaming = replace(
        second,
        writes=WriteStatus(
            failed=1,
            core_upload_active=True,
            progress=UploadProgress(1, 60, 300, bytes_per_second=1_000),
        ),
    )
    status = tooltip_text((uploading, streaming), translation, version).splitlines()
    assert status[0] == idle
    assert status[1] == _("Mounts needing attention: %(count)s") % {"count": 1}
    assert status[2].endswith(f"27 % (1{decimal}50 KB/s)")
    unmeasured = replace(streaming, writes=replace(streaming.writes, progress=None))
    unknown = tooltip_text((uploading, unmeasured), translation, None).splitlines()
    assert unknown[0] == idle.replace(f" {version}", "")
    assert unknown[2] == _("Uploading: %(progress)s") % {"progress": _("Unknown")}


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
        assert _("Cache handles could not be checked.") not in text
    elif cache_open is None:
        assert _("Cache handles could not be checked.") in text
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
    assert _("Cache handles could not be checked.") in write_text(live, _)
    measured = replace(observation, writes=WriteStatus(2, 3, 4, 5))
    assert write_text(measured, _).endswith(
        write_text(replace(measured, pid=123), _).split(" — ")[0]
    )


@pytest.mark.parametrize(
    "sample",
    [
        "queued",
        "error",
        "vfs_failure",
        "core_failure",
        "unknown_transfer",
        "upload",
        "stream",
        "download",
        "cache_error",
        "late_upload",
        "late_stats_failure",
        "late_namespace_change",
        "open_cache",
        "unknown_cache",
        "nonzero_exit",
    ],
)
def test_unmount_only_blocks_confirmed_uploads(unit_configs, monkeypatch, sample):
    service, item, process = mount_service(unit_configs, cache_dirs=True)
    identity = item.profile_id
    original = process.call.side_effect
    retained = service.store.previous(identity)
    sampled_core = False
    if sample in {"open_cache", "unknown_cache"}:
        service.observations[identity] = MountObservation(
            identity,
            writes=WriteStatus(cache_open=True if sample == "open_cache" else None),
        )

    def call(route, values=None):
        nonlocal sampled_core
        if route == "core/quit":
            process.alive.return_value = False
            return {}
        if route == "vfs/queue":
            pytest.fail("Unmount does not read the per-file queue")
        if route == "core/stats":
            sampled_core = True
            if sample == "core_failure":
                raise OperationError(Issue.RC)
            core = {"errors": 2 if sample == "error" else 0}
            if sample == "stream":
                core["transferring"] = [{"dstFs": "test:"}]
            elif sample == "download":
                core["transferring"] = [{"srcFs": "test:"}]
            elif sample == "unknown_transfer":
                core["transferring"] = [{}]
            return core
        data = original(route, values)
        if route == "vfs/stats":
            if sample == "vfs_failure" or (
                sampled_core and sample == "late_stats_failure"
            ):
                raise OperationError(Issue.RC)
            disk = data["diskCache"]
            disk["uploadsQueued"] = int(sample == "queued")
            disk["uploadsInProgress"] = int(
                sample == "upload" or (sample == "late_upload" and sampled_core)
            )
            disk["erroredFiles"] = int(sample == "cache_error")
            if sampled_core and sample == "late_namespace_change":
                disk["path"] = str(process.cache / "other-data")
        return data

    monkeypatch.setattr(
        "btclone.application.mounts.cache_open_files",
        lambda *args, **kwargs: pytest.fail("Unmount does not scan cache handles"),
    )
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    monkeypatch.setattr(service.configurations, "reload", lambda: None)
    process.call.side_effect = call
    if sample == "nonzero_exit":
        process.process.poll.return_value = 1
    result = service.stop(identity, writers_closed=True)
    if sample in {"upload", "late_upload", "stream"}:
        assert result.state == MountState.BLOCKED
        assert result.issue == Issue.MOUNT_UPLOAD_ACTIVE
        assert service.active()
        process.dispose.assert_not_called()
        assert "core/quit" not in [call.args[0] for call in process.call.call_args_list]
    else:
        assert result.state == MountState.STOPPED and not service.active()
        process.dispose.assert_called_once_with()
        assert result.retained == (sample not in {"download", "error", "unknown_cache"})
        assert service.store.previous(identity) == (
            retained if result.retained else None
        )
        assert service.inspect(identity) == result
    if sample == "error":
        assert result.writes.failed == 2
        assert result.attention_issue == Issue.NONE
    if sample == "queued":
        assert result.writes.queued == 1
    if sample == "late_stats_failure":
        assert result.writes.queued is None and result.writes.uploading is None
    if sample == "late_namespace_change":
        assert service.store.recorded_cache_paths(identity) == (
            str(process.cache / "data"),
            str(process.cache / "metadata"),
        )


def test_cancelled_status_check_keeps_mount_and_retained_cache(unit_configs):
    service, item, process = mount_service(unit_configs)
    cached = process.cache / "cached"
    write_private(cached, b"retained write")
    retained = service.store.previous(item.profile_id)
    cancel = Event()
    original = process.call.side_effect

    def call(route, values=None):
        if route == "core/stats":
            cancel.set()
        return original(route, values)

    process.call.side_effect = call
    with pytest.raises(OperationError, match="cancelled"):
        service.stop(item.profile_id, writers_closed=True, cancel=cancel)
    assert cancel.is_set()
    assert service.active()
    assert service.store.previous(item.profile_id) == retained
    assert cached.read_bytes() == b"retained write"
    assert "core/quit" not in [call.args[0] for call in process.call.call_args_list]
    process.dispose.assert_not_called()


def test_late_queue_entry_invalidates_idle_upload_counters(unit_configs):
    service, item, process = mount_service(unit_configs, cache_dirs=True)
    process.uploads = MountUploads()
    original = process.call.side_effect

    def call(route, values=None):
        if route == "vfs/queue":
            # WinFsp closed the file after the last idle counter sample.
            return {"queue": [{"name": "late.bin", "size": 20, "uploading": False}]}
        return original(route, values)

    process.call.side_effect = call
    writes = service.inspect(item.profile_id).writes
    assert not writes.clear
    assert writes.queued is None and writes.uploading is None
    assert writes.progress is not None and writes.progress.pending_files == 1

    process.call.side_effect = original
    settled = service.inspect(item.profile_id).writes
    assert settled.clear and settled.progress is None


@pytest.mark.parametrize("cancel_at", ["vfs/stats", "core/stats"])
def test_cancelled_upload_inspection_preserves_last_observation(
    unit_configs, cancel_at
):
    service, item, process = mount_service(unit_configs, cache_dirs=True)
    process.uploads = MountUploads()
    previous = service.inspect(item.profile_id)

    def call(route, values=None):
        if route == cancel_at:
            raise OperationError(Issue.CANCELLED)
        assert route == "vfs/stats"
        raise OperationError(Issue.RC)

    process.call.side_effect = call
    with pytest.raises(OperationError) as error:
        service.inspect(item.profile_id)
    assert error.value.issue == Issue.CANCELLED
    assert service.observations[item.profile_id] == previous
    assert service.active()
    process.dispose.assert_not_called()


def test_vfs_stats_failure_preserves_only_fresh_upload_measurements(unit_configs):
    service, item, process = mount_service(unit_configs)
    process.uploads = MountUploads()
    reported_bytes = iter((25, 60))

    def call(route, values=None):
        if route == "vfs/stats":
            raise OperationError(Issue.RC)
        assert route == "core/stats"
        if (done := next(reported_bytes, None)) is None:
            process.rc_verified = False
            raise OperationError(Issue.RC)
        return {
            "transferring": [
                {"name": "up", "dstFs": "remote:", "bytes": done, "speedAvg": 12},
                {"name": "down", "srcFs": "remote:", "bytes": 100, "speedAvg": 25},
            ],
        }

    process.call.side_effect = call
    for expected in (25, 60):
        observed = service.inspect(item.profile_id)
        assert observed.state == MountState.DEGRADED and observed.issue == Issue.RC
        assert observed.rc and not observed.ready
        assert observed.writes == WriteStatus(
            progress=UploadProgress(None, expected, bytes_per_second=12),
            core_upload_active=True,
        )
        assert not observed.writes.clear
    unavailable = service.inspect(item.profile_id)
    assert unavailable.state == MountState.DEGRADED and unavailable.issue == Issue.RC
    assert not unavailable.rc and unavailable.writes == WriteStatus()
    process.filesystem_ready.assert_not_called()


@pytest.mark.parametrize("language", LANGUAGES)
def test_upload_text_formats_bytes_and_rate_when_the_total_is_unknown(language):
    _ = CatalogTranslation(language).gettext
    observation = MountObservation(
        str(uuid4()),
        MountState.DEGRADED,
        pid=123,
        writes=WriteStatus(
            progress=UploadProgress(None, 25_433, bytes_per_second=1_234_567)
        ),
    )
    text = upload_text(observation, _, language)
    assert localize_expected("25.43 KB", language) in text
    assert localize_expected("1.23 MB/s", language) in text
    assert "%" not in text


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_status_tracks_handles_without_losing_counters(workspace, language):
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
                writes=WriteStatus(
                    2,
                    3,
                    0,
                    1,
                    observed,
                    progress=UploadProgress(
                        5, index * 25, 100, bytes_per_second=(index + 1) * 1_250_000
                    ),
                ),
            )
            view.render((item,), (observation,), {})
            if index == 0:
                view.table.Select(0)
                view.table.SetFocus()
            app.Yield()
            text = view.table.GetItemText(0, 5)
            assert text == write_text(observation, translation.gettext)
            assert all(str(number) in text for number in (2, 3, 0, 1))
            upload = view.table.GetItemText(0, 6)
            assert f"{index * 25} %" in upload
            assert f"{(index + 1) * 1.25:.2f} MB/s" in upload
            details = detail_text(
                item, observation, str(workspace), translation.gettext
            )
            assert text in details and upload in details
            assert view.selected() == item
        inactive = MountObservation(
            item.profile_id, MountState.NEEDS_ACTION, retained=True
        )
        view.render((item,), (inactive,), {})
        app.Yield()
        text = view.table.GetItemText(0, 5)
        assert view.table.GetItemText(0, 6) == translation.gettext("None")
        assert text == translation.gettext(
            "Upload status will be checked when mounting."
        )
        assert text in detail_text(item, inactive, str(workspace), translation.gettext)
        assert view.selected() == item
        view.table.DeleteAllItems()
        view.render((item,), (inactive,), {})
        assert view.table.GetItemCount() == 1
        assert view.table.GetItemText(0, 5) == text
        historical = replace(
            observation,
            writes=WriteStatus(0, 0, 2, 0, False, historical_errors_only=True),
        )
        view.render((item,), (historical,), {})
        assert view.table.GetItemText(0, 4) == translation.gettext("Mounted")
        assert view.table.GetItemText(0, 5) == write_text(
            historical, translation.gettext
        )
        assert view.table.GetItemText(0, 6) == translation.gettext("None")
        assert not view.attention.text
        view.table.Select(0)
        view.table.SetFocus()
        app.Yield()
        for retry, caption in (
            (UploadRetry.WAITING, "Waiting to retry upload"),
            (UploadRetry.UPLOADING, "Retrying upload"),
        ):
            retrying = replace(
                observation,
                writes=replace(observation.writes, failed=1, retry=retry),
            )
            view.render((item,), (retrying,), {})
            assert view.table.GetItemText(0, 4) == translation.gettext(caption)
            assert view.table.GetItemText(0, 5) == write_text(
                retrying, translation.gettext
            )
            assert not view.attention.text
            assert view.selected() == item
        degraded = replace(
            observation,
            state=MountState.DEGRADED,
            issue=Issue.RC,
            writes=WriteStatus(
                progress=UploadProgress(None, 25_000, bytes_per_second=1_250_000)
            ),
        )
        view.render((item,), (degraded,), {})
        assert view.table.GetItemText(0, 4) == translation.gettext("Degraded")
        partial = view.table.GetItemText(0, 6)
        assert "25.00 KB" in partial and "1.25 MB/s" in partial and "%" not in partial
        assert partial in detail_text(
            item, degraded, str(workspace), translation.gettext
        )
        assert view.selected() == item
        view.render((item,), (replace(degraded, writes=WriteStatus()),), {})
        assert view.table.GetItemText(0, 6) == translation.gettext("Unknown")
        blocked = replace(
            observation,
            state=MountState.BLOCKED,
            issue=Issue.MOUNT_UPLOAD_ACTIVE,
            writes=WriteStatus(0, 0, 0, 1),
        )
        view.render((item,), (blocked,), {})
        assert view.table.GetItemText(0, 6) == translation.gettext("Unknown")
    finally:
        if handle is not None:
            handle.Close()
        frame.Destroy()
        app.Yield()
        app.Destroy()
