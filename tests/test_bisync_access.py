"""Actionable access-check failures without weakening Bisync safety or defaults."""

from dataclasses import replace

import pytest
from catalog_helpers import LANGUAGES, CatalogTranslation
from test_bisync import bisync
from test_transfers import log_error, run

from btclone.domain.bisync import BisyncOptions
from btclone.domain.transfers import TransferDiagnostic, TransferKind, TransferState
from btclone.domain.transfers import TransferDiagnosticKind as Kind
from btclone.infrastructure.transfer_store import decode, encode
from btclone.ui.bisync_text import access_check_failure, access_check_notice
from btclone.ui.transfer_text import detail_text, diagnostic_text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("filename", ["", "ACCESS_OK"])
@pytest.mark.parametrize("preview", [False, True])
def test_recorded_access_failure_explains_setup_and_keeps_error_category(
    language, filename, preview
):
    translation = CatalogTranslation(language)
    options = BisyncOptions(check_access=True, check_filename=filename)
    failed = run(
        profile=bisync(bisync=options),
        state=TransferState.FAILED,
        preview=preview,
        diagnostics=(
            TransferDiagnostic(Kind.BISYNC_ACCESS),
            TransferDiagnostic(Kind.BISYNC_RESYNC),
        ),
    )
    # The saved category restores the same guidance after restart.
    restored = decode(encode(failed, 262144), run=True)
    hint = access_check_failure(restored, translation.gettext)
    assert hint and (filename or "RCLONE_TEST") in hint
    assert hint in detail_text(restored, translation.gettext, translation.language)
    assert all(
        diagnostic_text(d, translation.gettext)
        in detail_text(restored, translation.gettext)
        for d in failed.diagnostics
    )
    if language == "de":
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
        {"diagnostics": (TransferDiagnostic(Kind.HTTP, 403),)},
        {"diagnostics": ()},
        {"profile": bisync()},
        {"profile": replace(bisync(), kind=TransferKind.COPY)},
    ],
)
def test_other_failures_and_disabled_access_checks_do_not_get_misleading_help(changes):
    failed = run(
        profile=bisync(bisync=BisyncOptions(check_access=True)),
        state=TransferState.FAILED,
        diagnostics=(TransferDiagnostic(Kind.BISYNC_ACCESS),),
    )
    assert not access_check_failure(replace(failed, **changes), lambda s: s)


def test_retained_access_category_alone_is_enough_for_guidance():
    failed = log_error(
        run(
            profile=bisync(bisync=BisyncOptions(check_access=True)),
            state=TransferState.FAILED,
        ),
        "\x1b[31mBisync critical error: check file check failed\x1b[0m",
        object="private-marker",
    )
    assert failed.diagnostics == (TransferDiagnostic(Kind.BISYNC_ACCESS),)
    assert access_check_failure(failed, lambda s: s)
