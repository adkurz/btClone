"""Discover packaged gettext catalogs and apply independent domain fallbacks."""

import gettext
import locale
import struct
from collections.abc import Collection
from datetime import datetime
from importlib.resources import files
from pathlib import Path

from babel.core import Locale, UnknownLocaleError
from babel.dates import format_datetime

from btclone.domain.models import Language, language_preference
from btclone.infrastructure.remote_metadata_text import DOMAIN, RemoteMetadataText

APPLICATION_DOMAIN = "btclone"


def _resource_root() -> Path:
    return Path(str(files("btclone") / "resources" / "locale"))


def _catalog_languages(root: Path, domain: str) -> frozenset[str]:
    languages = set()
    for path in root.glob(f"*/LC_MESSAGES/{domain}.mo"):
        code = path.parent.parent.name
        try:
            if code != Language.SYSTEM and path.is_file():
                Locale.parse(language_preference(code))
                languages.add(code)
        except ValueError, UnknownLocaleError:
            continue
    return frozenset(languages)


def _matches(code: str, available: Collection[str]) -> tuple[str, ...]:
    names = {name.replace("-", "_").lower(): name for name in sorted(available)}
    parts = code.replace("-", "_").lower().split("_")
    return tuple(
        names[key]
        for length in range(len(parts), 0, -1)
        if (key := "_".join(parts[:length])) in names
    )


def resolve_language(
    preference: str, system: str | None = None, *, available: Collection[str]
) -> str:
    code = preference
    if preference == Language.SYSTEM:
        code = (locale.getlocale()[0] if system is None else system) or ""
    matches = _matches(code, available)
    return matches[0] if matches else Language.ENGLISH


class Translation:
    def __init__(self, preference: str, directory: Path | None = None) -> None:
        root = directory or _resource_root()
        self.application_languages = _catalog_languages(root, APPLICATION_DOMAIN)
        metadata_languages = _catalog_languages(root, DOMAIN)
        available = self.application_languages | metadata_languages | {Language.ENGLISH}
        self.languages = (
            Language.ENGLISH.value,
            *sorted(available - {Language.ENGLISH}),
        )
        # Read Babel display-name data during startup, before showing wx dialogs.
        self._language_names = {
            code: Locale.parse(code).get_display_name() or code
            for code in self.languages
        }
        self.language = resolve_language(preference, available=available)
        self.catalog_failed = preference != Language.SYSTEM and not _matches(
            preference, available
        )

        app_languages = _matches(self.language, self.application_languages)
        app_catalog, ui_language, damaged = _load_chain(
            root, app_languages, APPLICATION_DOMAIN
        )
        # German is a required application resource. A damaged or missing
        # German catalog retains the existing English startup recovery.
        if app_catalog is None and self.language == Language.GERMAN:
            self.language = Language.ENGLISH
            damaged = True
        self.ui_language = ui_language or Language.ENGLISH
        self.catalog_failed |= damaged
        self.catalog = app_catalog or gettext.NullTranslations()

        metadata_codes = _matches(self.language, metadata_languages)
        if (
            Language.ENGLISH in metadata_languages
            and Language.ENGLISH not in metadata_codes
        ):
            metadata_codes += (Language.ENGLISH,)
        self.metadata_catalog, _, _ = _load_chain(root, metadata_codes, DOMAIN)

    def has_application_language(self, code: str) -> bool:
        return bool(_matches(code, self.application_languages | {Language.ENGLISH}))

    def language_name(self, code: str) -> str:
        return self._language_names[code]

    def remote_metadata(self, backend: str) -> RemoteMetadataText:
        return RemoteMetadataText(backend, self.metadata_catalog)

    def gettext(self, message: str) -> str:
        return self.catalog.gettext(message)

    def time(self, timestamp: datetime) -> str:
        return format_datetime(
            timestamp.astimezone(), format="short", locale=self.language
        )


def _load_chain(
    root: Path, languages: tuple[str, ...], domain: str
) -> tuple[gettext.NullTranslations | None, str | None, bool]:
    catalog: gettext.NullTranslations | None = None
    damaged = False
    loaded_language = None
    for language in reversed(languages):
        try:
            with (root / language / "LC_MESSAGES" / f"{domain}.mo").open(
                "rb"
            ) as stream:
                current = gettext.GNUTranslations(stream)
        except OSError, EOFError, UnicodeError, ValueError, struct.error, LookupError:
            damaged = True
            continue
        if catalog is not None:
            current.add_fallback(catalog)
        catalog = current
        loaded_language = language
    return catalog, loaded_language, damaged
