"""Exercise every PO/MO resource independently of the UI language selector."""

import gettext
import importlib.util
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from babel.numbers import format_decimal

ROOT = Path(__file__).resolve().parents[1]
LOCALE = ROOT / "src/btclone/resources/locale"
spec = importlib.util.spec_from_file_location(
    "translations", ROOT / "scripts/translations.py"
)
translations = importlib.util.module_from_spec(spec)
spec.loader.exec_module(translations)
CATALOG_PATHS = translations.catalog_paths(LOCALE)
CATALOG_LANGUAGES = tuple(path.parent.parent.name for path in CATALOG_PATHS)
LANGUAGES = tuple(dict.fromkeys(("en", *CATALOG_LANGUAGES)))


def localize_expected(value: str, language: str) -> str:
    """Format fixed numeric expectations with each locale's separators/grouping."""
    number, separator, unit = value.partition(" ")
    decimals = len(number.partition(".")[2])
    pattern = "#,##0" + ("." + "0" * decimals if decimals else "")
    return (
        format_decimal(
            Decimal(number.replace(",", "")), format=pattern, locale=language
        )
        + separator
        + unit
    )


@dataclass
class CatalogTranslation:
    """Load compiled test resources strictly; never mask a missing MO by fallback."""

    language: str
    catalog: gettext.NullTranslations = field(init=False)

    def __post_init__(self) -> None:
        if self.language not in LANGUAGES:
            raise ValueError(f"Undiscovered test language: {self.language}")
        self.catalog = gettext.NullTranslations()
        if self.language in CATALOG_LANGUAGES:
            with (LOCALE / self.language / "LC_MESSAGES/btclone.mo").open(
                "rb"
            ) as stream:
                self.catalog = gettext.GNUTranslations(stream)

    def gettext(self, message: str) -> str:
        return self.catalog.gettext(message)
