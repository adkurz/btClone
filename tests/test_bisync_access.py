"""Actionable access-check failures without weakening Bisync safety or defaults."""

from dataclasses import replace

import pytest
from test_bisync import bisync
from test_transfers import run

from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Language
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.transfer_store import decode, encode
from btclone.ui.bisync_text import access_check_failure, access_check_notice
from btclone.ui.transfer_text import detail_text


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("filename", ["", "ACCESS_OK"])
@pytest.mark.parametrize("preview", [False, True])
def test_recorded_access_failure_explains_setup_and_keeps_original_error(
    language, filename, preview
):
    translation = Translation(language)
    options = BisyncOptions(check_access=True, check_filename=filename)
    failed = run(
        profile=bisync(bisync=options),
        state=TransferState.FAILED,
        preview=preview,
        diagnostics=(
            "Access test failed: Path1 count 0, Path2 count 0 - RCLONE_TEST",
            "Bisync critical error: check file check failed",
            "Bisync aborted. Must run --resync to recover.",
        ),
    )
    # Existing recorded history gains the explanation without a data migration.
    restored = decode(encode(failed, 262144), run=True)
    hint = access_check_failure(restored, translation.gettext)
    assert hint and (filename or "RCLONE_TEST") in hint
    assert hint in detail_text(restored, translation.gettext, translation.language)
    assert all(
        d in detail_text(restored, translation.gettext) for d in failed.diagnostics
    )
    if language == Language.GERMAN:
        assert hint != access_check_failure(restored, lambda s: s)
        assert access_check_notice(translation.gettext) != access_check_notice(
            lambda s: s
        )
    assert restored == failed and options.arguments()[0] == "--check-access"


@pytest.mark.parametrize(
    "changes",
    [
        {"state": TransferState.SUCCEEDED},
        {"state": TransferState.CANCELLED},
        {"diagnostics": ("Failed to create file system: 403 Forbidden",)},
        {"diagnostics": ()},
        {"profile": bisync()},
        {"profile": replace(bisync(), kind=TransferKind.COPY)},
    ],
)
def test_other_failures_and_disabled_access_checks_do_not_get_misleading_help(changes):
    failed = run(
        profile=bisync(bisync=BisyncOptions(check_access=True)),
        state=TransferState.FAILED,
        diagnostics=("Access test failed: Path1 count 1, Path2 count 0 - RCLONE_TEST",),
    )
    assert not access_check_failure(replace(failed, **changes), lambda s: s)


def test_retained_critical_check_message_alone_is_enough_for_guidance():
    failed = run(
        profile=bisync(bisync=BisyncOptions(check_access=True)),
        state=TransferState.FAILED,
        diagnostics=("Bisync critical error: check file check failed",),
    )
    assert access_check_failure(failed, lambda s: s)
