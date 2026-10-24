"""Adaptive SI sizes, exact rounding, localized displays and unchanged metrics."""

import pytest
from test_transfers import run

from btclone.domain.models import Language, SizeUnit
from btclone.domain.transfers import TransferMetrics
from btclone.infrastructure.localization import Translation
from btclone.ui.transfer_metrics import byte_size, megabytes
from btclone.ui.transfers_panel import detail_text, review_text


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize(
    "value,expected",
    [
        (0, "0"),
        (1, "0.000001"),
        (999_999, "0.999999"),
        (1_000_000, "1"),
        (1_048_576, "1.048576"),
        (1_234_567, "1.234567"),
        (1_500_000.5, "1.5"),
        (1_234_567_890, "1,234.56789"),
        (2**63 - 1, "9,223,372,036,854.775807"),
    ],
)
def test_saved_bandwidth_megabytes_preserve_precision(language, value, expected):
    if language == "de":
        expected = expected.translate(str.maketrans(",.", ".,"))
    assert megabytes(value, language) == expected


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize(
    "value,expected",
    [
        (0, "0.00 KB"),
        (1, "0.00 KB"),
        (5, "0.01 KB"),
        (999, "1.00 KB"),
        (1_000, "1.00 KB"),
        (1_234, "1.23 KB"),
        (1_235, "1.24 KB"),
        (1_234.5, "1.23 KB"),
        (999_994, "999.99 KB"),
        (999_995, "1.00 MB"),
        (1_000_000, "1.00 MB"),
        (1_048_576, "1.05 MB"),
        (1_234_567, "1.23 MB"),
        (1_235_000, "1.24 MB"),
        (999_994_999, "999.99 MB"),
        (999_995_000, "1.00 GB"),
        (1_000_000_000, "1.00 GB"),
        (1_234_567_890, "1.23 GB"),
        (1_235_000_000, "1.24 GB"),
        (1_000_000_000_000, "1,000.00 GB"),
        (2**63 - 1, "9,223,372,036.85 GB"),
    ],
)
def test_byte_sizes_choose_decimal_unit_and_round_half_up(language, value, expected):
    if language == "de":
        expected = expected.translate(str.maketrans(",.", ".,"))
    assert byte_size(value, language) == expected


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize(
    "unit,expected",
    [
        (SizeUnit.AUTOMATIC, "1.23 GB"),
        (SizeUnit.BYTES, "1,234,567,890.00 Bytes"),
        (SizeUnit.KB, "1,234,567.89 KB"),
        (SizeUnit.MB, "1,234.57 MB"),
        (SizeUnit.GB, "1.23 GB"),
    ],
)
def test_fixed_units_never_promote_and_reach_summary_and_details(
    language, unit, expected
):
    translation = Translation(Language(language))
    if language == "de":
        expected = expected.translate(str.maketrans(",.", ".,"))
    assert byte_size(1_234_567_890, language, unit) == expected
    metrics = TransferMetrics(
        bytes=1_234_567_890, total=1_234_567_890, speed=1_234_567_890
    )
    measured = run(metrics=metrics, preview=False)
    for text in (
        detail_text(measured, translation.gettext, language, unit),
        review_text(measured, translation.gettext, language, unit),
    ):
        assert text.count(expected) == 3
        assert expected + "/s" in text
    preview = run(metrics=metrics)
    assert expected in review_text(preview, translation.gettext, language, unit)
    assert expected + "/s" not in review_text(
        preview, translation.gettext, language, unit
    )
    unknown = detail_text(run(preview=False), translation.gettext, language, unit)
    assert translation.gettext("Unknown") in unknown
    assert all(suffix not in unknown for suffix in ("Bytes", "KB", "MB", "GB"))
    assert measured.metrics == metrics


@pytest.mark.parametrize(
    "unit", [SizeUnit.BYTES, SizeUnit.KB, SizeUnit.MB, SizeUnit.GB]
)
@pytest.mark.parametrize("value", [0, 1, 999_995, 2**63 - 1])
def test_fixed_units_keep_zero_small_and_large_values_in_selected_unit(unit, value):
    result = byte_size(value, "en", unit)
    assert result.endswith(
        " " + ("Bytes" if unit == SizeUnit.BYTES else unit.value.upper())
    )
    assert len(result.split(" ")[0].split(".")[1]) == 2


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_details_and_review_convert_sizes_and_speed_only(language):
    translation = Translation(language)
    metrics = TransferMetrics(
        bytes=1_234_567, total=2_000_000_000, speed=500_000.5, eta=7, transfers=3
    )
    measured = run(metrics=metrics, preview=False)
    text = detail_text(measured, translation.gettext, translation.language)
    expected = (
        "Übertragen: 1,23 MB von 2,00 GB\n"
        "Geschwindigkeit: 500,00 KB/s; Restzeit: 7 Sekunden\n"
        "Abgeschlossene Dateien: 3"
        if language == Language.GERMAN
        else "Transferred: 1.23 MB of 2.00 GB\n"
        "Speed: 500.00 KB/s; remaining time: 7 seconds\nCompleted files: 3"
    )
    assert expected in text
    assert detail_text(
        measured, translation.gettext, translation.language, show_exit_code=False
    ) in review_text(measured, translation.gettext, translation.language)
    assert measured.metrics == metrics
    unknown = detail_text(run(preview=False), translation.gettext, translation.language)
    expected_unknown = (
        "Übertragen: Unbekannt von Unbekannt\nGeschwindigkeit: Unbekannt"
        if language == Language.GERMAN
        else "Transferred: Unknown of Unknown\nSpeed: Unknown"
    )
    assert expected_unknown in unknown


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize(
    "total,speed",
    [
        (None, None),
        (0, 0),
        (1_234, 500),
        (1_234_567, 500_000),
        (2_000_000_000, 500_000),
    ],
)
def test_preview_shows_planned_work_without_runtime_speed_or_completion(
    language, total, speed
):
    translation = Translation(language)
    metrics = TransferMetrics(
        bytes=0, total=total, speed=speed, eta=7, transfers=99, checks=6, errors=1
    )
    preview = run(metrics=metrics, added=2, changed=3, matched=4)
    amount = (
        translation.gettext("Unknown")
        if total is None
        else byte_size(total, translation.language)
    )
    expected = (
        f"Zu übertragen: {amount}\nZu übertragende Dateien: 5\n"
        "Verglichene Dateien: 6; Fehler: 1"
        if language == Language.GERMAN
        else f"To transfer: {amount}\nFiles to transfer: 5\n"
        "Compared files: 6; errors: 1"
    )
    for text in (
        detail_text(preview, translation.gettext, translation.language),
        review_text(preview, translation.gettext, translation.language),
    ):
        assert expected in text
        for completed_label in (
            "Übertragen:",
            "Abgeschlossene Dateien:",
            "Geschwindigkeit:",
            "Restzeit:",
            "Transferred:",
            "Completed files:",
            "Speed:",
            "remaining time:",
        ):
            assert completed_label not in text
    assert preview.metrics == metrics and preview.preview
