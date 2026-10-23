"""Display measured byte values in decimal megabytes without changing storage."""

from decimal import Decimal

from babel.numbers import format_decimal


def megabytes(value: int | float, language: str) -> str:
    """Use SI MB (1,000,000 bytes), retaining byte precision for file sizes."""
    return format_decimal(
        Decimal(str(value)) / Decimal(1_000_000),
        format="#,##0.######",
        locale=language,
    )
