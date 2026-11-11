"""Safe error retention, legacy history and complete byte counts with failures."""

import io
import json
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_transfers import run

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import MAX_DIAGNOSTICS, TransferMetrics, TransferState
from btclone.infrastructure.transfer_diagnostics import TransferDiagnostics, sanitize
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import TransferStore, decode, encode
from btclone.ui.transfers_panel import detail_text, run_status_text


@pytest.mark.parametrize(
    "message,secret",
    [
        (
            "Failed: https://user:canary-secret@host/path?access_token=private 423 Locked",
            "canary-secret",
        ),
        ("Failed: password=canary-secret 403 Forbidden", "canary-secret"),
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
def test_redaction_precedes_retention_and_persistence(message, secret):
    result = TransferDiagnostics().retain(run(), message)
    assert result.diagnostics and "Failed:" in result.diagnostics[0]
    assert secret not in repr(result) and secret not in encode(result, 262144)
    assert "redacted" in result.diagnostics[0] or "\n" in message


def test_bounds_duplicates_controls_and_invalid_values():
    diagnostics = TransferDiagnostics()
    result = diagnostics.retain(run(), "Failed: 423 Locked", "folder/content.txt")
    assert result.diagnostics == ("folder/content.txt: Failed: 423 Locked",)
    assert (
        diagnostics.retain(result, "Failed: 423 Locked", "folder/content.txt") == result
    )
    for i in range(MAX_DIAGNOSTICS + 5):
        result = diagnostics.retain(result, f"Error {i}: 503 Service Unavailable")
    assert len(result.diagnostics) == MAX_DIAGNOSTICS and result.diagnostics_truncated
    assert result.diagnostics[0].startswith("folder/content.txt:")
    # Limits apply after redaction; credentials crossing the boundary stay hidden.
    result = TransferDiagnostics().retain(
        run(), "ordinary words " * 150 + "password=canary-secret"
    )
    assert len(result.diagnostics[0]) == 1024 and result.diagnostics_truncated
    assert "canary" not in repr(result)
    assert (
        sanitize("error\x00\x1b\u202e\ud800 403 Forbidden")[0] == "error 403 Forbidden"
    )
    assert sanitize("") == ("", False)
    assert not TransferDiagnostics().retain(run(), "\x00").diagnostics
    for values in (
        {"diagnostics": ["invalid"]},
        {"diagnostics": (12,)},
        {"diagnostics": ("x\nprivate",)},
        {"diagnostics": ("x" * 1025,)},
        {"diagnostics": ("x",) * (MAX_DIAGNOSTICS + 1)},
        {"diagnostics_truncated": 1},
    ):
        with pytest.raises(ValueError):
            replace(run(), **values)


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
    assert process.run.diagnostics == (
        "folder/content.txt: Failed to copy: 423 Locked",
    )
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
    assert process.run.diagnostics == (
        "Failed to create file system: directory not found",
    )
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
        {"level": "error", "msg": f"Distinct error {i}"}
        for i in range(MAX_DIAGNOSTICS - 1)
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
        "file-0.txt: HTTP 423 Locked",
        *(f"Distinct error {i}" for i in range(MAX_DIAGNOSTICS - 2)),
        summary + " [redacted credential]",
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
    assert (
        len(process.run.diagnostics) == 1
        and "403 Forbidden" in process.run.diagnostics[0]
    )
    assert process.run.diagnostics_truncated and "canary" not in repr(process.run)


def test_long_object_name_cannot_hide_the_actual_error():
    result = TransferDiagnostics().retain(
        run(), "Failed to copy: 423 Locked", "folder name/" * 100
    )
    assert "Failed to copy: 423 Locked" in result.diagnostics[0]
    assert result.diagnostics_truncated


def test_unicode_error_budget_keeps_large_runs_readable(workspace):
    original = run()
    original = replace(
        original,
        profile=replace(original.profile, includes=("🦉" * 1024,) * 31),
        source="🦉" * 8192,
        destination="🦉" * 8192,
        config_path="🦉" * 8192,
    )
    encode(original.profile, 131072)
    diagnostics = TransferDiagnostics()
    for i in range(MAX_DIAGNOSTICS):
        original = diagnostics.retain(original, f"Error {i}: " + "🦉" * 512)
    assert (
        original.diagnostics_truncated
        and 0 < len(original.diagnostics) < MAX_DIAGNOSTICS
    )
    earlier = original.diagnostics
    summary = "Failed to copy: " + "🦉" * 1024
    original = diagnostics.retain_log(original, {"level": "notice", "msg": summary})
    assert len(original.diagnostics) < len(earlier)
    assert original.diagnostics[:-1] == earlier[: len(original.diagnostics) - 1]
    assert original.diagnostics[-1] == summary[:1024]
    store = TransferStore(workspace)
    store.record(original)
    assert TransferStore(workspace).history() == (original,)


def test_sqlite_reopen_legacy_and_recovery_preserve_diagnostics(workspace):
    store = TransferStore(workspace)
    original = TransferDiagnostics().retain(
        run(), "Failed to copy: 503 Service Unavailable", "content.txt"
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
    failed = TransferDiagnostics().retain(
        run(state=TransferState.FAILED), "Failed to copy: 423 Locked", "content.txt"
    )
    details = detail_text(failed, _)
    assert "content.txt: Failed to copy: 423 Locked" in details
    assert (
        _("rclone error messages (sensitive details removed; original language):")
        in details
    )
    assert _(
        "Open Transfer > Details to review the recorded error messages."
    ) in run_status_text(failed, _)
    clipped = detail_text(replace(failed, diagnostics_truncated=True), _)
    assert (
        _(
            "Some error messages or message text were omitted because of the diagnostic limits."
        )
        in clipped
    )
    legacy = detail_text(replace(failed, diagnostics=()), _)
    assert _("No detailed rclone error was recorded for this run.") in legacy
