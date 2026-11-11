"""Bisync persistence, upstream-default delegation and one-shot review authority."""

import io
import json
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_transfers import profile, run

from btclone.domain.bisync import RESYNC_MODES, BisyncOptions
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    Endpoint,
    TransferDiagnostic,
    TransferDiagnosticKind,
    TransferKind,
    TransferState,
)
from btclone.infrastructure.bisync_runtime import (
    BisyncPreview,
    baseline,
    work_directory,
)
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.transfer_process import TransferProcess, arguments
from btclone.infrastructure.transfer_store import TransferStore, decode, encode
from btclone.ui.transfer_text import detail_text, profile_text, review_text


def bisync(**kwargs):
    return replace(profile(), kind=TransferKind.BISYNC, **kwargs)


def test_bisync_defaults_omit_behavior_overrides():
    p = bisync()
    assert p.bisync.arguments() == []
    args = arguments(run(profile=p), "s", "d", "")
    assert args[:3] == ["bisync", "s", "d"]
    assert "--dry-run" in args
    for flag in (
        "--combined",
        "--retries",
        "--max-delete",
        "--resync",
        "--resilient",
        "--recover",
        "--force",
        "--check-access",
        "--compare",
        "--conflict-resolve",
        "--conflict-loser",
        "--check-sync",
    ):
        assert flag not in args


@pytest.mark.parametrize("mode", RESYNC_MODES)
def test_resync_mode_is_one_run_not_profile_or_normal_retry(mode, workspace):
    p = bisync()
    r = run(profile=p, bisync_resync=mode)
    args = arguments(r, "s", "d", "")
    assert "--resync" in args
    assert ("--resync-mode" in args) == (mode != "default")
    assert decode(encode(r, 262144), run=True) == r
    store = TransferStore(workspace)
    store.save(p)
    store.record(r)
    store.recover()
    assert store.profiles() == (p,)
    assert not hasattr(p, "bisync_resync")
    assert store.history()[0].state == TransferState.INTERRUPTED
    assert "--resync" not in arguments(run(profile=store.profiles()[0]), "s", "d", "")


@pytest.mark.parametrize(
    "settings",
    [
        {"max_delete": 0},
        {"max_delete": 100},
        {"force": True},
        {"conflict_resolve": "none"},
        {"conflict_resolve": "path1"},
        {"conflict_resolve": "path2"},
        {"conflict_resolve": "newer"},
        {"conflict_resolve": "older"},
        {"conflict_resolve": "larger"},
        {"conflict_resolve": "smaller"},
        {"conflict_loser": "num"},
        {"conflict_loser": "pathname"},
        {"conflict_loser": "delete"},
        {"conflict_suffix": "a,b"},
        {"compare": "size,modtime,checksum"},
        {"check_sync": "true"},
        {"check_sync": "false"},
        {"check_sync": "only"},
        {"check_access": True},
        {"check_filename": "CHECK"},
        {"resilient": True},
        {"recover": True},
        {"create_empty_src_dirs": True},
        {"remove_empty_dirs": True},
        {"no_cleanup": True},
        {"ignore_listing_checksum": True},
        {"no_slow_hash": True},
        {"slow_hash_sync_only": True},
        {"download_hash": True},
        {"max_lock": "2m"},
    ],
)
def test_each_override_roundtrips_and_reaches_rclone(settings, workspace):
    options = BisyncOptions(**settings)
    p = bisync(bisync=options)
    store = TransferStore(workspace)
    store.save(p)
    assert TransferStore(workspace).profiles() == (p,)
    for key, value in settings.items():
        args = arguments(run(profile=p), "s", "d", "")
        flag = "--" + key.replace("_", "-")
        assert flag in args
        if type(value) is not bool:
            assert args[args.index(flag) + 1] == str(value)


@pytest.mark.parametrize(
    "settings",
    [
        {"max_delete": -1},
        {"max_delete": 101},
        {"max_delete": True},
        {"max_delete": 1.5},
        {"force": "false"},
        {"recover": 1},
        {"conflict_resolve": "--force"},
        {"conflict_loser": "unknown"},
        {"check_sync": "invalid"},
        {"compare": "size,size"},
        {"compare": "unknown"},
        {"conflict_suffix": "x\n--force"},
        {"max_lock": None},
        {"check_filename": "a" * 1025},
    ],
)
def test_untrusted_overrides_rejected(settings):
    with pytest.raises(ValueError):
        BisyncOptions(**settings)


def test_old_profiles_decode_without_bisync_fields():
    p = profile()
    raw = asdict(p)
    raw.pop("bisync")
    raw.pop("source_backup")
    assert decode(json.dumps(raw)) == p


def test_source_backup_and_per_side_backup_arguments():
    p = bisync(
        source_backup=Endpoint("C:\\versions-one"), backup=Endpoint("C:\\versions-two")
    )
    r = run(profile=p)
    args = arguments(r, "s", "d", "C:\\versions-two", source_backup="C:\\versions-one")
    assert "--backup-dir" not in args
    assert args[args.index("--backup-dir1") + 1].endswith("/" + r.run_id)
    assert args[args.index("--backup-dir2") + 1].endswith("/" + r.run_id)
    with pytest.raises(ValueError):
        replace(p, kind=TransferKind.COPY)
    # Different remote UUIDs can resolve to the same filesystem (e.g. aliases).
    # Rclone validates filesystem compatibility; UUID equality is not required.
    assert replace(p, source_backup=Endpoint("versions", str(uuid4()))).source_backup
    with pytest.raises(ValueError):
        run(profile=p, bisync_resync="none")
    with pytest.raises(ValueError):
        run(bisync_resync="default")


def test_large_valid_tuning_values_are_preserved_without_small_caps():
    p = bisync(transfers=64, checkers=128, bandwidth=10**13, max_delete=2000000)
    args = arguments(run(profile=p), "s", "d", "")
    assert args[args.index("--transfers") + 1] == "64"
    assert args[args.index("--checkers") + 1] == "128"


def test_working_state_is_durable_and_scoped(workspace):
    prepare_directory(workspace)
    p = bisync()
    r = run(profile=p)
    work = work_directory(workspace, r, "one", "two")
    (work / "retained.lst").write_text("retained baseline")
    assert (
        work_directory(workspace, replace(r, run_id=str(uuid4())), "one", "two") == work
    )
    assert (work / "retained.lst").read_text() == "retained baseline"
    for other in (
        replace(p, profile_id=str(uuid4())),
        replace(p, config_id=str(uuid4())),
        replace(p, excludes=("*.tmp",)),
        replace(p, checksum=True),
    ):
        assert (
            work_directory(workspace, replace(r, profile=other), "one", "two") != work
        )
    assert work_directory(workspace, r, "different", "two") != work
    assert (
        work_directory(workspace, r, "one", "two", local_roots=("C:\\resolved-alias",))
        != work
    )
    assert (work / "retained.lst").exists()


def test_review_refuses_changed_state_and_ignores_disposable_dry_files(workspace):
    prepare_directory(workspace)
    (workspace / "state.lst").write_bytes(b"reviewed state")
    (workspace / "state.lst-dry").write_bytes(b"disposable")
    report = BisyncPreview(str(uuid4()))
    report.directory = workspace
    report.baseline = baseline(workspace)
    report.finish(True)
    report.verify_baseline()
    (workspace / "state.lst-dry").write_bytes(b"changed disposable")
    report.verify_baseline()
    (workspace / "state.lst").write_bytes(b"different baseline")
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        report.verify_baseline()
    report.directory = None
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        report.verify_baseline()


def test_bisync_report_is_bounded_sanitized_and_session_only(monkeypatch):
    import btclone.infrastructure.bisync_runtime as runtime

    report = BisyncPreview(str(uuid4()))
    report.add({"msg": "ignored stats", "stats": {"bytes": 9}})
    report.add({"msg": None})
    report.add({"msg": "Skipped copy", "object": "file.txt"})
    report.add({"msg": "Failed https://user:secret@host/private password=secret"})
    monkeypatch.setattr(runtime, "MAX_REPORT", report.size + 1)
    report.add({"msg": "one more line"})
    assert report.truncated
    report.finish(True)
    report.require_complete()
    assert "file.txt: Skipped copy" in report.text
    assert "secret" not in report.text
    assert "ignored stats" not in report.text
    report.close()
    assert not report.text
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        report.require_complete()


def test_process_drains_json_report_and_preserves_failure():
    p = bisync()
    process = TransferProcess(SimpleNamespace(), run(profile=p))
    report = process.catalog = BisyncPreview(process.run.run_id)
    raw = [
        {"msg": "Skipped copy", "object": "file.txt", "skipped": "copy"},
        {"level": "error", "msg": "Must run --resync"},
        {"stats": {"bytes": 5, "errors": 1}},
    ]
    process._read(
        io.BytesIO(b"".join(json.dumps(item).encode() + b"\n" for item in raw)), False
    )
    report.finish(False)
    assert not report.complete
    assert "Skipped copy" in report.text
    assert process.run.metrics.bytes == 5
    assert process.run.diagnostics == (
        TransferDiagnostic(TransferDiagnosticKind.BISYNC_RESYNC),
    )
    process._read(io.BytesIO(b"unexpected report\n"), True)
    assert process.issue == Issue.TRANSFER_FAILED


def test_bisync_has_no_extra_whole_job_deadline():
    process = TransferProcess(SimpleNamespace(), run(profile=bisync()))
    process.started = -1000000
    process.process = MagicMock()
    process.process.poll.return_value = None
    process.tree = MagicMock()
    assert process.inspect().state == TransferState.PREVIEWING
    process.tree.close.assert_not_called()
    process.request_cancel()
    process.tree.close.assert_called_once()


@pytest.mark.parametrize("raw", [b"bare sensitive data\n", b"[]\n", b"null\n"])
def test_invalid_bisync_json_cannot_authorize_success(raw):
    process = TransferProcess(SimpleNamespace(), run(profile=bisync()))
    process.catalog = BisyncPreview(process.run.run_id)
    process._read(io.BytesIO(raw), False)
    assert process.issue == Issue.TRANSFER_FAILED
    assert not process.run.diagnostics


@pytest.mark.parametrize("language", LANGUAGES)
def test_bisync_text_never_claims_one_way_counts(language):
    translation = CatalogTranslation(language)
    _ = translation.gettext
    p = bisync(bisync=BisyncOptions(max_delete=75))
    r = run(profile=p, state=TransferState.REVIEW, bisync_resync="default")
    text = review_text(r, _, translation.language)
    assert _("Expected changes") not in text
    assert _("Actual deletions: %(deletes)s").split(":")[0] not in text
    assert "75%" in text and "75%" in profile_text(p, _)
    assert "Bisync" in detail_text(replace(r, preview=False), _)
