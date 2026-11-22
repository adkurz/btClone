"""Localized decimal transfer sizes and rates; stored byte values stay exact."""

from decimal import ROUND_HALF_UP, Decimal, getcontext, localcontext

from babel.numbers import format_decimal, format_percent

from btclone.domain.models import SizeUnit
from btclone.domain.transfers import TransferRun
from btclone.infrastructure.localization import Translation


def transfer_percentage(run: TransferRun) -> int | None:
    """Calculate byte progress only from an actual run with a measured total."""
    m = run.metrics
    if run.preview or m.bytes is None or not m.total:
        return None
    return min(100, m.bytes * 100 // m.total)


def percentage_text(percentage: int | None, translation: Translation) -> str:
    _ = translation.gettext
    if percentage is None:
        return _("Unknown")
    return format_percent(percentage / 100, format="0 %", locale=translation.language)


def byte_size(
    value: int | float, language: str, size_unit: SizeUnit = SizeUnit.AUTOMATIC
) -> str:
    """Use the saved unit or choose SI KB/MB/GB; round half up to two places.

    KB is the smallest displayed unit; GB is the largest. Promote a rounded
    1,000 KB/MB to the next unit in automatic mode only. Fixed units never change.
    """
    amount = Decimal(str(value))
    # Preserve room for two decimals even when a finite RC rate has a large exponent.
    with localcontext(prec=max(getcontext().prec, amount.adjusted() + 4)):
        return _byte_size(amount, language, size_unit)


def _byte_size(amount: Decimal, language: str, size_unit: SizeUnit) -> str:
    if size_unit != SizeUnit.AUTOMATIC:
        divisor, unit = {
            SizeUnit.BYTES: (1, "Bytes"),
            SizeUnit.KB: (1_000, "KB"),
            SizeUnit.MB: (1_000_000, "MB"),
            SizeUnit.GB: (1_000_000_000, "GB"),
        }[size_unit]
        rounded = (amount / divisor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{format_decimal(rounded, format='#,##0.00', locale=language)} {unit}"
    amount /= 1_000
    for unit in ("KB", "MB", "GB"):
        rounded = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if rounded < 1_000 or unit == "GB":
            return (
                f"{format_decimal(rounded, format='#,##0.00', locale=language)} {unit}"
            )
        amount /= 1_000
    raise AssertionError("GB is the final display unit")


def megabytes(value: int | float, language: str) -> str:
    """Keep saved bandwidth limits precise in SI MB (1,000,000 bytes)."""
    return format_decimal(
        Decimal(str(value)) / Decimal(1_000_000),
        format="#,##0.######",
        locale=language,
    )
