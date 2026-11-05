"""Resource-aware gettext with safe English fallback and Babel display formatting."""

import gettext
import locale
import struct
from datetime import datetime
from importlib.resources import files
from pathlib import Path

from babel.dates import format_datetime

from btclone.domain.models import Language
from btclone.infrastructure.remote_metadata_text import DOMAIN, RemoteMetadataText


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
        root = directory or Path(str(files("btclone") / "resources" / "locale"))
        if self.language == "de":
            catalog = _load_catalog(root, "de", "btclone")
            if catalog is None:
                self.catalog_failed = True
                self.language = "en"
            else:
                self.catalog = catalog
        # The sparse upstream catalog can fall back independently of the app UI.
        english = _load_catalog(root, "en", DOMAIN)
        localized = (
            _load_catalog(root, self.language, DOMAIN)
            if self.language != "en"
            else None
        )
        if localized is not None and english is not None:
            localized.add_fallback(english)
        self.metadata_catalog = localized or english

    def remote_metadata(self, backend: str) -> RemoteMetadataText:
        return RemoteMetadataText(backend, self.metadata_catalog)

    def gettext(self, message: str) -> str:
        return self.catalog.gettext(message)

    def time(self, timestamp: datetime) -> str:
        return format_datetime(
            timestamp.astimezone(), format="short", locale=self.language
        )


def _load_catalog(
    root: Path, language: str, domain: str
) -> gettext.NullTranslations | None:
    try:
        with (root / language / "LC_MESSAGES" / f"{domain}.mo").open("rb") as stream:
            return gettext.GNUTranslations(stream)
    except OSError, EOFError, UnicodeError, ValueError, struct.error, LookupError:
        return None
