"""Decimal MB conversion, localized displays and unchanged byte metrics."""

import pytest
from test_transfers import run

from btclone.domain.models import Language
from btclone.domain.transfers import TransferMetrics
from btclone.infrastructure.localization import Translation
from btclone.ui.transfer_metrics import megabytes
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
def test_megabytes_use_decimal_units_and_preserve_byte_precision(
    language, value, expected
):
    if language == "de":
        expected = expected.translate(str.maketrans(",.", ".,"))
    assert megabytes(value, language) == expected


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_details_and_review_convert_sizes_and_speed_only(language):
    translation = Translation(language)
    metrics = TransferMetrics(
        bytes=1_234_567, total=2_000_000, speed=500_000.5, eta=7, transfers=3
    )
    measured = run(metrics=metrics)
    text = detail_text(measured, translation.gettext, translation.language)
    expected = (
        "Übertragen: 1,234567 MB von 2 MB\n"
        "Geschwindigkeit: 0,5 MB/s; Restzeit: 7 Sekunden\n"
        "Abgeschlossene Dateien: 3"
        if language == Language.GERMAN
        else "Transferred: 1.234567 MB of 2 MB\n"
        "Speed: 0.5 MB/s; remaining time: 7 seconds\nCompleted files: 3"
    )
    assert expected in text
    assert text in review_text(measured, translation.gettext, translation.language)
    assert measured.metrics == metrics
    unknown = detail_text(run(), translation.gettext, translation.language)
    expected_unknown = (
        "Übertragen: Unbekannt MB von Unbekannt MB\nGeschwindigkeit: Unbekannt MB/s"
        if language == Language.GERMAN
        else "Transferred: Unknown MB of Unknown MB\nSpeed: Unknown MB/s"
    )
    assert expected_unknown in unknown
