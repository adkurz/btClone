"""Safe error retention, legacy history and complete byte counts with failures."""

import io
import json
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_transfers import log_error, run

from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneCause
from btclone.domain.transfers import (
    MAX_DIAGNOSTICS,
    TransferDiagnostic,
    TransferMetrics,
    TransferState,
)
from btclone.domain.transfers import TransferDiagnosticKind as Kind
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import TransferStore, decode, encode
from btclone.ui.transfer_text import (
    detail_text,
    diagnostic_text,
    transfer_diagnostic_fields,
)


@pytest.mark.parametrize(
    "message,secret",
    [
        (
            "Failed: https://user:canary-secret@host/path?access_token=private 423 Locked",
            "canary-secret",
        ),
        ("Failed: password=canary-secret 403 Forbidden", "canary-secret"),
        ("Failed: password\tcanary-secret", "canary-secret"),
        ("Failed: canary-secret: 423 Locked", "canary-secret"),
        ("Failed: 'canary-secret\ncontinuation'", "canary-secret"),
        ("Failed: \u202ecanary-secret", "canary-secret"),
        ("Failed: access_token: canary-secret 401 Unauthorized", "canary-secret"),
        ('Failed: client_secret="canary secret" 403 Forbidden', "canary secret"),
        ("Failed: Authorization: Bearer canary-secret", "canary-secret"),
        ("Failed: Cookie: session=canary-secret", "canary-secret"),
        ('Failed: "arbitrary private value" 423 Locked', "arbitrary private value"),
        ("Failed: 'arbitrary private value' 423 Locked", "arbitrary private value"),
        ("Failed: custom_option=canary-secret 403 Forbidden", "canary-secret"),
        ('Failed: {"unusual_field":"canary-secret"}', "canary-secret"),
        ("Failed: 503 Service Unavailable <xml>canary-secret</xml>", "canary-secret"),
        ("Failed: 503 Service Unavailable\ncanary-secret", "canary-secret"),
        ("Failed: response body: canary-secret", "canary-secret"),
        ("Failed: someone@example.invalid 403 Forbidden", "someone@example.invalid"),
        (
            "Failed: eyJlongUnlabelledOpaqueCredentialCanary 401 Unauthorized",
            "eyJlongUnlabelledOpaqueCredentialCanary",
        ),
        ("Failed: s3://user:canary-secret@host/key 403 Forbidden", "canary-secret"),
        ("Failed: to\u200bken: canary secret with spaces", "canary"),
        ("Failed: \x1b[31mpassword\x1b[0m=canary secret with spaces", "canary"),
        ("Failed: private_key: canary secret with spaces", "canary"),
        ("Failed: custom_option=canary secret with spaces", "canary"),
    ],
)
def test_upstream_text_never_enters_result_or_sqlite(workspace, message, secret):
    result = log_error(
        run(state=TransferState.FAILED), message, object="private-file-canary"
    )
    store = TransferStore(workspace)
    store.record(result)
    reopened = TransferStore(workspace).history()[0]
    assert reopened == result and result.diagnostics
    assert secret not in repr(result) and "private-file-canary" not in repr(result)
    assert secret.encode() not in store.path.read_bytes()
    assert b"private-file-canary" not in store.path.read_bytes()
    assert secret not in detail_text(reopened, lambda s: s)


@pytest.mark.parametrize(
    "entry",
    [
        "raw-text",
        {"kind": "raw-text", "status": None},
        {"kind": "http", "status": "503"},
        {"kind": "http", "status": 600},
        {"kind": "http", "status": True},
        {"kind": "error", "status": 503},
        {"kind": "http", "status": 503, "message": "raw-text"},
    ],
)
def test_typed_history_rejects_arbitrary_data(entry):
    raw = asdict(run())
    raw["diagnostics"] = [entry]
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        decode(json.dumps(raw), run=True)


@pytest.mark.parametrize(
    ("message", "kind", "status"),
    [
        ("lookup private-host-canary: no such host", Kind.DNS, None),
        ("x509: private-certificate-canary", Kind.TLS, None),
        ("no space left on device: /private-disk-canary", Kind.SPACE, None),
        ("private-provider-canary: operation error: StatusCode: 429", Kind.HTTP, 429),
    ],
)
def test_recognized_transfer_causes_round_trip_without_private_data(
    message, kind, status
):
    failed = log_error(
        replace(
            run(state=TransferState.FAILED),
            source="/private-source-canary",
            destination="/private-destination-canary",
            config_path="/private-config-canary",
            rclone_version="1.76.0",
        ),
        message,
    )
    assert failed.diagnostics == (TransferDiagnostic(kind, status),)
    restored = decode(encode(failed, 262144), run=True)
    assert restored == failed
    fields = transfer_diagnostic_fields(failed, str)
    assert "1.76.0" in fields and "canary" not in fields


def test_reported_statuses_are_deduplicated_independently_of_paths():
    first = log_error(run(), "Failed: 423 Locked", object="folder/content.txt")
    duplicate = log_error(first, "HTTP 423", object="another.txt")
    assert duplicate == first
    assert duplicate.diagnostics == (TransferDiagnostic(Kind.HTTP, 423),)
    assert log_error(run(), "HTTP 123456").diagnostics == (
        TransferDiagnostic(Kind.ERROR),
    )


def test_server_error_history_explains_the_cause_without_displaying_http_500():
    failed = log_error(run(state=TransferState.FAILED), "500 Internal Server Error")
    restored = decode(encode(failed, 262144), run=True)
    assert restored.diagnostics[0].cause == RcloneCause.SERVER_ERROR
    assert "500" not in diagnostic_text(restored.diagnostics[0], str)
    assert "500" not in transfer_diagnostic_fields(restored, str)


def test_stream_preserves_errors_without_untrusted_json_fields_or_tail():
    process = TransferProcess(SimpleNamespace(), run(preview=False))
    rows = [
        {
            "level": "error",
            "msg": "Failed to copy: 423 Locked",
            "object": "folder/content.txt",
            "password": "canary-secret",
        },
        {
            "level": "notice",
            "msg": "stats",
            "stats": {"bytes": 42, "totalBytes": 42, "errors": 1, "transfers": 69},
        },
        {"level": "info", "msg": "private informational text"},
        {"level": "error", "msg": 7, "object": "do not stringify"},
    ]
    process._read(
        io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in rows)), False
    )
    assert process.run.diagnostics == (TransferDiagnostic(Kind.HTTP, 423),)
    assert process.run.metrics.bytes == process.run.metrics.total == 42
    assert "canary" not in repr(process.run) and "private informational" not in repr(
        process.run
    )
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 1
    failed = process.inspect()
    assert (
        failed.state == TransferState.FAILED and failed.issue == Issue.TRANSFER_FAILED
    )
    assert failed.diagnostics == process.run.diagnostics
    process._read(io.BytesIO(b"x" * 70000 + b"canary-tail\n"), False)
    assert process.issue == Issue.OUTPUT_LIMIT and process.run.diagnostics_truncated
    assert "canary-tail" not in repr(process.run)


def test_plain_startup_error_and_failed_attempt_do_not_override_final_success():
    process = TransferProcess(SimpleNamespace(), run(preview=False))
    process._read(
        io.BytesIO(b"Failed to create file system: directory not found\n"), False
    )
    assert process.run.diagnostics == (TransferDiagnostic(Kind.PATH),)
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 0
    process.run = replace(process.run, metrics=TransferMetrics(errors=0))
    assert process.inspect().state == TransferState.SUCCEEDED


@pytest.mark.parametrize("preview", [True, False])
@pytest.mark.parametrize(
    "summary_prefix",
    ["Failed to copy: ", "Failed to copy with 28 errors: last error was: "],
)
def test_final_notice_survives_message_limit_and_sqlite_reopen(
    workspace, preview, summary_prefix
):
    process = TransferProcess(SimpleNamespace(), run(preview=preview))
    rows = [
        {"level": "error", "msg": "HTTP 423 Locked", "object": f"file-{i}.txt"}
        for i in range(MAX_DIAGNOSTICS + 1)
    ]
    rows += [
        {"level": "error", "msg": f"HTTP {450 + i}"} for i in range(MAX_DIAGNOSTICS - 1)
    ]
    summary = summary_prefix + "HTTP 403 Forbidden"
    rows += [
        {"level": "notice", "msg": summary + " token=summary-secret"},
        {"level": "notice", "msg": "ordinary private notice"},
        {"level": "notice", "msg": "Failed to sync: unrelated command"},
        {
            "level": "notice",
            "msg": "Failed to copy: per-file notice",
            "object": "a.txt",
        },
        {
            "level": "notice",
            "msg": "Failed to copy: stats notice",
            "stats": {"errors": 28},
        },
        {"level": "error", "msg": "late ordinary error"},
    ]
    process._read(
        io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in rows)), False
    )
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 1
    failed = process.inspect()
    assert failed.state == TransferState.FAILED and failed.metrics.errors == 28
    assert failed.diagnostics == (
        TransferDiagnostic(Kind.HTTP, 423),
        *(TransferDiagnostic(Kind.HTTP, 450 + i) for i in range(MAX_DIAGNOSTICS - 2)),
        TransferDiagnostic(Kind.HTTP, 403),
    )
    assert failed.diagnostics_truncated
    TransferStore(workspace).record(failed)
    assert TransferStore(workspace).history() == (failed,)
    assert "summary-secret" not in encode(failed, 262144)


def test_unstructured_continuations_cannot_store_bare_secrets():
    process = TransferProcess(SimpleNamespace(), run())
    process._read(
        io.BytesIO(
            b"2026/10/22 22:00:00 CRITICAL: Failed to create file system: 403 Forbidden\n"
            b"  canary-private-continuation\n"
            b'{"password": canary-malformed-json}\n'
        ),
        False,
    )
    assert process.run.diagnostics == (TransferDiagnostic(Kind.HTTP, 403),)
    assert process.run.diagnostics_truncated and "canary" not in repr(process.run)


def test_diagnostics_keep_large_unicode_runs_readable(workspace):
    original = run()
    original = replace(
        original,
        profile=replace(original.profile, includes=("🦉" * 1024,) * 31),
        source="🦉" * 8192,
        destination="🦉" * 8192,
        config_path="🦉" * 8192,
    )
    encode(original.profile, 131072)
    for i in range(MAX_DIAGNOSTICS):
        original = log_error(original, f"HTTP {450 + i}: " + "🦉" * 512)
    assert len(original.diagnostics) == MAX_DIAGNOSTICS
    store = TransferStore(workspace)
    store.record(original)
    assert TransferStore(workspace).history() == (original,)


@pytest.mark.parametrize("version", [1, 2])
def test_upgrade_removes_legacy_text_from_all_rows_before_read_or_backup(
    workspace, version
):
    store = TransferStore(workspace)
    original = run(
        state=TransferState.FAILED,
        issue=Issue.TRANSFER_FAILED,
        metrics=TransferMetrics(bytes=42, errors=1),
    )
    store.save(original.profile)
    raw = asdict(original)
    raw["diagnostics"] = ["legacy-secret-canary", "private-path: 423 Locked"]
    with store.connect() as db:
        if version == 1:
            db.execute("DROP INDEX history_profile")
        db.execute(f"PRAGMA user_version={version}")
        cursor = db.execute(
            "INSERT INTO history VALUES (?,?)", (original.run_id, json.dumps(raw))
        )
        rowid = cursor.lastrowid
    assert b"legacy-secret-canary" in store.path.read_bytes()

    upgraded = TransferStore(workspace)
    assert (
        upgraded.history()
        == upgraded.latest()
        == (replace(original, diagnostics_truncated=True),)
    )
    assert upgraded.profiles() == (original.profile,)
    with upgraded.connect() as db:
        assert db.execute("SELECT rowid FROM history").fetchone() == (rowid,)
        assert db.execute("PRAGMA user_version").fetchone() == (3,)
    backups = tuple(workspace.glob("transfers-v1-*.sqlite3.backup"))
    assert len(backups) == (1 if version == 1 else 0)
    for path in (store.path, *backups):
        assert b"legacy-secret-canary" not in path.read_bytes()
        assert b"private-path" not in path.read_bytes()


def test_sqlite_reopen_legacy_and_recovery_preserve_diagnostics(workspace):
    store = TransferStore(workspace)
    original = log_error(
        run(), "Failed to copy: 503 Service Unavailable", object="content.txt"
    )
    store.record(original)
    reopened = TransferStore(workspace)
    assert reopened.history() == (original,)
    reopened.recover()
    recovered = reopened.history()[0]
    assert recovered.diagnostics == original.diagnostics
    assert recovered.state == TransferState.INTERRUPTED
    raw = asdict(original)
    del raw["diagnostics"], raw["diagnostics_truncated"]
    assert decode(json.dumps(raw), run=True).diagnostics == ()
    raw["diagnostics"] = "invalid string"
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        decode(json.dumps(raw), run=True)


@pytest.mark.parametrize("language", LANGUAGES)
def test_localized_details_show_errors_bounds_and_missing_legacy_text(language):
    _ = CatalogTranslation(language).gettext
    failed = log_error(
        run(state=TransferState.FAILED),
        "Failed to copy: 423 Locked",
        object="content.txt",
    )
    details = detail_text(failed, _)
    assert diagnostic_text(failed.diagnostics[0], _) in details
    assert "423" in details and "content.txt" not in details
    if language != "en":
        assert diagnostic_text(failed.diagnostics[0], _) != diagnostic_text(
            failed.diagnostics[0], lambda s: s
        )
