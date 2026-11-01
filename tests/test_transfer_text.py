"""Readable EN/DE summaries retain outcomes, safeguards and saved settings."""

from dataclasses import replace
from uuid import uuid4

import pytest
from test_transfers import profile, run

from btclone.domain.models import Issue, Language
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferMetrics,
    TransferState,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.transfer_text import (
    detail_text,
    profile_text,
    review_text,
    run_state_text,
    settings_text,
)


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_config_changes_need_a_new_preview_without_claiming_rclone_failed(language):
    translation = Translation(language)
    _ = translation.gettext
    interrupted = run(
        state=TransferState.INTERRUPTED, issue=Issue.TRANSFER_REVIEW, exit_code=0
    )
    text = detail_text(interrupted, _, translation.language)
    assert run_state_text(interrupted, _) == _("New preview required")
    assert issue_text(Issue.TRANSFER_REVIEW, _) in text
    assert _("No detailed rclone error was recorded for this run.") not in text
    failed = replace(interrupted, state=TransferState.FAILED, issue=Issue.CONFIG_ACCESS)
    text = detail_text(failed, _, translation.language)
    message = "rclone completed successfully. btClone could not validate the result. Review the message above."
    assert _(message) in text
    if language == Language.GERMAN:
        assert _(message) != message
    assert _("No detailed rclone error was recorded for this run.") not in text


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("exit_code", [None, 0, 9])
def test_review_omits_exit_code_and_preserves_errors_and_history(language, exit_code):
    translation = Translation(language)
    _ = translation.gettext
    failed = run(
        state=TransferState.FAILED,
        issue=Issue.TRANSFER_FAILED,
        exit_code=exit_code,
        diagnostics=("Failed to copy: 423 Locked",),
        diagnostics_truncated=True,
    )
    review = review_text(failed, _, translation.language)
    history = detail_text(failed, _, translation.language)
    label = "Rückgabecode:" if language == Language.GERMAN else "Exit code:"
    assert label not in review
    expected_code = _("Unknown") if exit_code is None else str(exit_code)
    assert f"{label} {expected_code}" in history
    for text in (review, history):
        assert issue_text(failed.issue, _) in text
        assert failed.diagnostics[0] in text
        assert (
            _(
                "Some error messages or message text were omitted because of the diagnostic limits."
            )
            in text
        )
    assert failed.exit_code == exit_code


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize(
    "kind", [TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC]
)
def test_review_removes_internal_ids_and_distinguishes_estimates(language, kind):
    translation = Translation(language)
    _ = translation.gettext
    source_id, destination_id = str(uuid4()), str(uuid4())
    p = replace(
        profile(),
        kind=kind,
        source=Endpoint("incoming", source_id),
        destination=Endpoint("outgoing", destination_id),
        backup=Endpoint("versions", destination_id),
        includes=("*.txt", "*.md"),
        excludes=("private/**",),
        bandwidth=1_234_567,
        transfers=3,
        checkers=5,
        max_delete=12,
        checksum=True,
    )
    preview = run(
        profile=p,
        state=TransferState.REVIEW,
        added=4,
        changed=2,
        removed=3,
        matched=5,
        report_errors=1,
        source="source:incoming",
        destination="target:outgoing",
        config_path=r"C:\settings\rclone.conf",
        metrics=TransferMetrics(deletes=3),
    )
    text = review_text(preview, _, translation.language)
    for identity in (
        preview.run_id,
        p.profile_id,
        p.config_id,
        source_id,
        destination_id,
    ):
        assert identity not in text
    assert "UUID" not in text and "%(" not in text
    assert _("Actual deletions: %(deletes)s").split(":")[0] not in text
    assert _("Preview only — no files have been changed.") in text
    assert _("Reported deletions (preview): %(deletes)s") % {"deletes": 3} in text
    assert (
        "Bereit zur Übertragung" if language == Language.GERMAN else "Ready to transfer"
    ) in text
    assert (
        "Bereit zur Prüfung" if language == Language.GERMAN else "Ready for review"
    ) not in text
    changes_heading = (
        "Erwartete Änderungen" if language == Language.GERMAN else "Expected changes"
    )
    assert changes_heading in text
    assert (
        _(
            "Expected changes\nNew files: %(added)s\nPossible overwrites: %(changed)s\nFiles only at destination: %(removed)s; expected deletions: %(deletes)s\nFiles to remove from source: %(source)s\nComparison errors: %(errors)s"
        )
        % {
            "added": 4,
            "changed": 2,
            "removed": 3,
            "deletes": 3 if kind == TransferKind.SYNC else 0,
            "source": 11 if kind == TransferKind.MOVE else 0,
            "errors": 1,
        }
        in text
    )
    assert text.index(changes_heading) < text.index("source:incoming")
    changes_section = next(
        section for section in text.split("\n\n") if section.startswith(changes_heading)
    )
    deletion = _("Reported deletions (preview): %(deletes)s") % {"deletes": 3}
    assert changes_section.endswith("\n" + deletion)
    assert text.count(deletion) == 1
    for retained in (
        p.name,
        "source:incoming",
        "target:outgoing",
        preview.config_path,
        "*.txt",
        "*.md",
        "private/**",
        "versions",
        _("Sync deletion limit: %(limit)s") % {"limit": 12},
        _("On the destination remote: %(path)s") % {"path": "versions"},
    ):
        assert retained in text
    assert (
        "1,234567 MB/s" if translation.language == "de" else "1.234567 MB/s"
    ) in text
    assert len(text.splitlines()) < 42
    # Stored identities, metrics and settings remain authoritative.
    assert preview.profile == p and preview.metrics.deletes == 3


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("deletes", [None, 0, 7])
def test_history_places_deletions_after_file_counts_and_keeps_failure_evidence(
    language, deletes
):
    translation = Translation(language)
    _ = translation.gettext
    failed = run(
        preview=False,
        state=TransferState.FAILED,
        issue=Issue.TRANSFER_FAILED,
        metrics=TransferMetrics(deletes=deletes, errors=2),
        diagnostics=("Failed to copy: 423 Locked",),
        diagnostics_truncated=True,
        exit_code=9,
        finished_at="2026-10-23T10:12:13+00:00",
    )
    text = detail_text(failed, _, translation.language)
    deletion = _("Actual deletions: %(deletes)s") % {
        "deletes": _("Unknown") if deletes is None else deletes,
    }
    assert deletion in text
    files_section = next(
        section
        for section in text.split("\n\n")
        if section.startswith(
            "Übertragen:" if language == Language.GERMAN else "Transferred:"
        )
    )
    assert files_section.endswith("\n" + deletion)
    assert text.count(deletion) == 1
    assert text.index(failed.profile.source.path) < text.index(deletion)
    assert (
        "Erwartete Änderungen" if language == Language.GERMAN else "Expected changes"
    ) not in text
    assert _("Preview only — no files have been changed.") not in text
    assert (
        "Rückgabecode: 9" if language == Language.GERMAN else "Exit code: 9"
    ) in text
    assert failed.diagnostics[0] in text
    assert (
        _(
            "Some error messages or message text were omitted because of the diagnostic limits."
        )
        in text
    )
    assert "2026" in text and failed.started_at not in text
    assert failed.run_id not in text and failed.profile.config_id not in text


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize(
    "limit,expected",
    [
        (None, "rclone default"),
        (-1, "Unlimited"),
        (0, "Blocked (0)"),
        (23, "23"),
    ],
)
def test_saved_profile_settings_explain_defaults_and_empty_values(
    language, limit, expected
):
    _ = Translation(language).gettext
    p = replace(profile(), max_delete=limit, bandwidth=0)
    text = profile_text(p, _)
    assert _("Sync deletion limit: %(limit)s") % {"limit": _(expected)} in text
    for expected_setting in (
        (
            "Bandbreite: Unbegrenzt",
            "Einbezogene Dateien: Alle Dateien",
            "Ausgeschlossene Dateien: Keine",
            "Versionssicherungen: Deaktiviert",
        )
        if language == Language.GERMAN
        else (
            "Bandwidth: Unlimited",
            "Included files: All files",
            "Excluded files: No exclusions",
            "Version backups: Disabled",
        )
    ):
        assert expected_setting in text
    assert p.config_id not in text and p.profile_id not in text
    assert _("rclone default") in settings_text(replace(p, bandwidth=None), _)
