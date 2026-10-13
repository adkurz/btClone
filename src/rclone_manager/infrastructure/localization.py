"""Resource-aware gettext with safe English fallback and Babel display formatting."""

import gettext
import locale
import struct
from datetime import datetime
from importlib.resources import files
from pathlib import Path

from babel.dates import format_datetime

from rclone_manager.domain.models import Language


def resolve_language(preference: Language, system: str | None = None) -> str:
    if preference != Language.SYSTEM:
        return preference.value
    value = system if system is not None else locale.getlocale()[0]
    return "de" if (value or "").lower().split("_")[0].split("-")[0] == "de" else "en"


class Translation:
    def __init__(self, preference: Language, directory: Path | None = None) -> None:
        self.language = resolve_language(preference)
        self.catalog_failed = False
        self.catalog: gettext.NullTranslations = gettext.NullTranslations()
        if self.language == "de":
            try:
                root = directory or Path(
                    str(files("rclone_manager") / "resources" / "locale")
                )
                with (root / "de" / "LC_MESSAGES" / "rclone_manager.mo").open(
                    "rb"
                ) as stream:
                    self.catalog = gettext.GNUTranslations(stream)
            except (
                OSError,
                EOFError,
                UnicodeError,
                ValueError,
                struct.error,
                LookupError,
            ):
                # gettext also rejects truncated tables with struct.error and
                # invalid declared character sets with LookupError. Damaged
                # resources must leave the initial English catalog usable.
                self.catalog_failed = True
                self.language = "en"

    def gettext(self, message: str) -> str:
        return self.catalog.gettext(message)

    def time(self, timestamp: datetime) -> str:
        return format_datetime(
            timestamp.astimezone(), format="short", locale=self.language
        )
