"""Localized decimal transfer sizes and rates; stored byte values stay exact."""

from decimal import ROUND_HALF_UP, Decimal

from babel.numbers import format_decimal


def byte_size(value: int | float, language: str) -> str:
    """Choose SI KB/MB/GB and round half up to exactly two decimal places.

    KB is the smallest displayed unit; GB is the largest. Promote a rounded
    1,000 KB/MB to the next unit to keep boundary values readable.
    """
    amount = Decimal(str(value)) / Decimal(1_000)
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
