"""All catalog languages retain transfer outcomes, safeguards and settings."""

from dataclasses import replace
from uuid import uuid4

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation, localize_expected
from test_transfers import profile, run

from btclone.domain.models import Issue
from btclone.domain.transfers import (
    Endpoint,
    TransferDiagnostic,
    TransferKind,
    TransferMetrics,
    TransferState,
)
from btclone.domain.transfers import (
    TransferDiagnosticKind as Kind,
)
from btclone.ui.messages import issue_text
from btclone.ui.transfer_text import (
    detail_text,
    diagnostic_text,
    operation_text,
    profile_text,
    review_text,
    run_state_text,
    run_status_text,
    settings_text,
)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    "state",
    [TransferState.RUNNING, TransferState.SUCCEEDED, TransferState.FAILED],
)
def test_job_status_distinguishes_operation_and_other_profile_changes(language, state):
    _ = CatalogTranslation(language).gettext
    saved = profile()
    actual = run(
        profile=replace(saved, kind=TransferKind.SYNC),
        preview=False,
        state=state,
        issue=Issue.TRANSFER_FAILED if state == TransferState.FAILED else Issue.NONE,
    )
    status = run_state_text(actual, _, saved_profile=saved)
    assert run_state_text(actual, _) in status
    assert operation_text(actual.profile.kind, _) in status
    assert operation_text(saved.kind, _) not in status
    assert run_status_text(actual, _, saved_profile=saved).splitlines() == [
        status,
        *run_status_text(actual, _).splitlines()[1:],
    ]
    for snapshot in (
        replace(saved, destination=Endpoint("C:\\other")),
        replace(saved, excludes=("*.tmp",)),
    ):
        changed = replace(actual, profile=snapshot)
        other_status = run_state_text(changed, _, saved_profile=saved)
        assert other_status != run_state_text(changed, _)
        assert operation_text(actual.profile.kind, _) not in other_status
        assert detail_text(changed, _, saved_profile=saved) != detail_text(changed, _)


@pytest.mark.parametrize("language", LANGUAGES)
def test_job_status_ignores_renames_unrelated_profiles_previews_and_temporary_runs(
    language,
):
    _ = CatalogTranslation(language).gettext
    saved = profile()
    actual = run(profile=saved, state=TransferState.SUCCEEDED, preview=False)
    other = replace(saved, kind=TransferKind.SYNC)
    for record, current in (
        (actual, saved),
        (actual, replace(saved, name="Renamed")),
        (actual, replace(other, profile_id=str(uuid4()))),
        (replace(actual, preview=True, state=TransferState.REVIEW), other),
        (replace(actual, temporary=True), other),
    ):
        for render in (run_state_text, run_status_text, detail_text):
            assert render(record, _, saved_profile=current) == render(record, _)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("kind", list(TransferKind))
@pytest.mark.parametrize("state", [TransferState.FAILED, TransferState.CANCELLED])
def test_preview_outcomes_do_not_claim_partial_transfers(language, kind, state):
    translation = CatalogTranslation(language)
    _ = translation.gettext
    preview = run(
        profile=replace(profile(), kind=kind),
        state=state,
        issue=Issue.TRANSFER_FAILED
        if state == TransferState.FAILED
        else Issue.CANCELLED,
        diagnostics=(TransferDiagnostic(Kind.PERMISSION),),
        exit_code=1,
    )
    actual = replace(preview, preview=False)
    assert run_state_text(preview, _) != run_state_text(actual, _)
    for render in (run_status_text, detail_text):
        preview_text, actual_text = render(preview, _), render(actual, _)
        assert run_state_text(preview, _) in preview_text
        assert run_state_text(actual, _) not in preview_text
        assert diagnostic_text(preview.diagnostics[0], _) in detail_text(preview, _)
        if state == TransferState.FAILED:
            assert issue_text(Issue.TRANSFER_FAILED, _) not in preview_text
            assert issue_text(Issue.TRANSFER_FAILED, _) in actual_text
        else:
            assert issue_text(Issue.CANCELLED, _) in preview_text
    # Only generic transfer failures need preview-specific guidance.
    unavailable = replace(preview, issue=Issue.CONFIG_ACCESS)
    assert issue_text(unavailable.issue, _) in run_status_text(unavailable, _)
    assert issue_text(unavailable.issue, _) in detail_text(unavailable, _)


@pytest.mark.parametrize("language", LANGUAGES)
def test_config_changes_need_a_new_preview_without_claiming_rclone_failed(language):
    translation = CatalogTranslation(language)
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
    if language == "de":
        assert _(message) != message
    assert _("No detailed rclone error was recorded for this run.") not in text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("exit_code", [None, 0, 9])
@pytest.mark.parametrize("preview", [False, True])
def test_review_omits_exit_code_and_preserves_errors_and_history(
    language, exit_code, preview
):
    translation = CatalogTranslation(language)
    _ = translation.gettext
    failed = run(
        state=TransferState.FAILED,
        issue=Issue.TRANSFER_FAILED,
        exit_code=exit_code,
        preview=preview,
        diagnostics=(TransferDiagnostic(Kind.HTTP, 423),),
        diagnostics_truncated=True,
    )
    review = review_text(failed, _, translation.language)
    history = detail_text(failed, _, translation.language)
    expected_code = _("Unknown") if exit_code is None else str(exit_code)
    code = _("Exit code: %(exit)s") % {"exit": expected_code}
    assert code not in review
    assert code in history
    for text in (review, history):
        assert (issue_text(failed.issue, _) in text) == (not preview)
        assert diagnostic_text(failed.diagnostics[0], _) in text
        assert _("Some diagnostic details are unavailable.") in text
    assert failed.exit_code == exit_code


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    "kind", [TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC]
)
def test_review_removes_internal_ids_and_distinguishes_estimates(language, kind):
    translation = CatalogTranslation(language)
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
    assert "%(" not in text
    assert _("Actual deletions: %(deletes)s").split(":")[0] not in text
    assert _("Preview only — no files have been changed.") in text
    assert _("Reported deletions (preview): %(deletes)s") % {"deletes": 3} in text
    assert run_state_text(preview, _) in text
    changes_heading = _(
        "Expected changes\nNew files: %(added)s\nPossible overwrites: %(changed)s\nFiles only at destination: %(removed)s; expected deletions: %(deletes)s\nFiles to remove from source: %(source)s\nComparison errors: %(errors)s"
    ).splitlines()[0]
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
        _("%(rate)s MB/s") % {"rate": localize_expected("1.234567", language)} in text
    )
    # Stored identities, metrics and settings remain authoritative.
    assert preview.profile == p and preview.metrics.deletes == 3


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("deletes", [None, 0, 7])
def test_history_places_deletions_after_file_counts_and_keeps_failure_evidence(
    language, deletes
):
    translation = CatalogTranslation(language)
    _ = translation.gettext
    failed = run(
        preview=False,
        state=TransferState.FAILED,
        issue=Issue.TRANSFER_FAILED,
        metrics=TransferMetrics(deletes=deletes, errors=2),
        diagnostics=(TransferDiagnostic(Kind.HTTP, 423),),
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
        section for section in text.split("\n\n") if deletion in section
    )
    assert files_section.endswith("\n" + deletion)
    assert text.count(deletion) == 1
    assert text.index(failed.profile.source.path) < text.index(deletion)
    assert (
        _("Reported deletions (preview): %(deletes)s")
        % {"deletes": _("Unknown") if deletes is None else deletes}
        not in text
    )
    changes_heading = _(
        "Expected changes\nNew files: %(added)s\nPossible overwrites: %(changed)s\nFiles only at destination: %(removed)s; expected deletions: %(deletes)s\nFiles to remove from source: %(source)s\nComparison errors: %(errors)s"
    ).splitlines()[0]
    assert changes_heading not in text
    assert _("Preview only — no files have been changed.") not in text
    assert _("Exit code: %(exit)s") % {"exit": 9} in text
    assert diagnostic_text(failed.diagnostics[0], _) in text
    assert _("Some diagnostic details are unavailable.") in text
    assert "2026" in text and failed.started_at not in text
    assert failed.run_id not in text and failed.profile.config_id not in text


@pytest.mark.parametrize("language", LANGUAGES)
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
    _ = CatalogTranslation(language).gettext
    p = replace(profile(), max_delete=limit, bandwidth=0)
    text = profile_text(p, _)
    assert _("Sync deletion limit: %(limit)s") % {"limit": _(expected)} in text
    expected_settings = _(
        "Included files: %(includes)s\nExcluded files: %(excludes)s\nBandwidth: %(bandwidth)s\nParallel transfers: %(transfers)s; checks: %(checkers)s\nCompare checksums: %(checksum)s\nVersion backups: %(backup)s"
    ) % {
        "includes": _("All files"),
        "excludes": _("No exclusions"),
        "bandwidth": _("Unlimited"),
        "transfers": _("rclone default"),
        "checkers": _("rclone default"),
        "checksum": _("No"),
        "backup": _("Disabled"),
    }
    assert expected_settings in text
    assert p.config_id not in text and p.profile_id not in text
    assert _("rclone default") in settings_text(replace(p, bandwidth=None), _)
