import importlib.util
import re
import struct
from pathlib import Path

import pytest
from catalog_helpers import CATALOG_PATHS, translations

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation, resolve_language


@pytest.mark.parametrize(
    "system,expected",
    [("de_DE", "de"), ("de-AT", "de"), ("en_US", "en"), ("fr_FR", "en"), ("", "en")],
)
def test_language_resolution(system, expected):
    assert resolve_language(Language.SYSTEM, system) == expected
    assert resolve_language(Language.ENGLISH, system) == "en"
    assert resolve_language(Language.GERMAN, system) == "de"


def test_real_catalog_and_fallback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    german = Translation(Language.GERMAN)
    assert not german.catalog_failed
    assert german.gettext("Preferences") == "Einstellungen"
    assert Translation(Language.ENGLISH).gettext("Preferences") == "Preferences"
    missing = Translation(Language.GERMAN, tmp_path)
    assert missing.catalog_failed and missing.gettext("Preferences") == "Preferences"


def test_german_catalog_uses_connection_terminology():
    from babel.messages.pofile import read_po

    path = (
        Path(__file__).resolve().parents[1]
        / "src/btclone/resources/locale/de/LC_MESSAGES/btclone.po"
    )
    with path.open("rb") as stream:
        catalog = read_po(stream, locale="de", abort_invalid=True)
    german = Translation(Language.GERMAN)
    for message in catalog:
        if not message.id:
            continue
        sources = message.id if isinstance(message.id, tuple) else (message.id,)
        values = (
            message.string if isinstance(message.string, tuple) else (message.string,)
        )
        for translated in values:
            # Technical placeholder keys and user values are never translated.
            text = re.sub(r"%\([^)]+\)[a-z]", "", translated).replace("&", "")
            assert not re.search(r"remote", text, re.IGNORECASE), message.id
        if isinstance(message.id, str):
            assert german.gettext(message.id) == message.string
        for source in sources:
            if re.search(r"\bremotes?\b", source, re.IGNORECASE):
                assert all("Verbindung" in value for value in values), message.id
    assert german.gettext("Choose remote type") == "Verbindungstyp wählen"
    assert german.gettext("Backend") == "Verbindungstyp"


def test_english_catalog_uses_remote_terminology():
    from babel.messages.pofile import read_po

    path = (
        Path(__file__).resolve().parents[1] / "src/btclone/resources/locale/btclone.pot"
    )
    with path.open("rb") as stream:
        catalog = read_po(stream, abort_invalid=True)
    network_message = (
        "The verified download could not complete. Check your connection or use an "
        "existing installation. No installer was started; retry when ready."
    )
    for message in catalog:
        sources = message.id if isinstance(message.id, tuple) else (message.id,)
        for source in sources:
            if source and source != network_message:
                assert not re.search(r"\bconnections?\b", source, re.IGNORECASE), source
    english = Translation(Language.ENGLISH)
    for source in ("Remotes", "Add remote", "Choose remote type", "Remote test result"):
        assert catalog.get(source) is not None
        assert english.gettext(source) == source


@pytest.mark.parametrize(
    "content",
    [
        b"broken",
        b"",
        b"x",
        struct.pack("<2I", 0x950412DE, 0),
        struct.pack("<7I", 0x950412DE, 0, 1, 28, 36, 0, 0),
    ],
    ids=["invalid-magic", "empty", "short-magic", "short-header", "missing-tables"],
)
def test_corrupt_catalog(tmp_path, content):
    path = tmp_path / "de" / "LC_MESSAGES"
    path.mkdir(parents=True)
    catalog = path / "btclone.mo"
    catalog.write_bytes(content)
    translation = Translation(Language.GERMAN, tmp_path)
    assert translation.catalog_failed and translation.language == "en"
    assert translation.gettext("Preferences") == "Preferences"
    assert catalog.read_bytes() == content


def test_catalog_with_unknown_charset_falls_back_without_rewriting(tmp_path):
    metadata = b"Content-Type: text/plain; charset=unknown-catalog-charset\n"
    # One empty msgid contains metadata; both tables and offsets are valid so
    # the actual gettext decoder reaches the damaged charset declaration.
    content = (
        struct.pack("<7I", 0x950412DE, 0, 1, 28, 36, 0, 0)
        + struct.pack("<4I", 0, 44, len(metadata), 45)
        + b"\0"
        + metadata
        + b"\0"
    )
    path = tmp_path / "de" / "LC_MESSAGES"
    path.mkdir(parents=True)
    catalog = path / "btclone.mo"
    catalog.write_bytes(content)
    translation = Translation(Language.GERMAN, tmp_path)
    assert translation.catalog_failed and translation.language == "en"
    assert translation.gettext("Preferences") == "Preferences"
    assert catalog.read_bytes() == content


@pytest.mark.parametrize(
    "catalog_path", CATALOG_PATHS, ids=lambda p: p.parent.parent.name
)
def test_catalog_validator_rejects_untranslated_and_placeholders(
    tmp_path, catalog_path
):
    from babel.messages.pofile import read_po, write_po

    path = Path(__file__).resolve().parents[1] / "scripts" / "translations.py"
    spec = importlib.util.spec_from_file_location("translations", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.validate(module.POT, catalog_path)
    with catalog_path.open("rb") as stream:
        catalog = read_po(stream, locale=catalog_path.parent.parent.name)
    message = catalog.get("Safe diagnostic code: %(code)s")
    for value in ("", "Diagnose: %(wrong)s"):
        message.string = value
        candidate = (
            tmp_path / catalog_path.parent.parent.name / "LC_MESSAGES/btclone.po"
        )
        candidate.parent.mkdir(parents=True, exist_ok=True)
        with candidate.open("wb") as stream:
            write_po(stream, catalog)
        with pytest.raises(ValueError):
            module.validate(module.POT, candidate)


@pytest.mark.parametrize("command", ["extract", "update", "compile"])
@pytest.mark.parametrize(
    "catalog_path", CATALOG_PATHS, ids=lambda p: p.parent.parent.name
)
def test_catalog_headers_follow_toml_bump_without_manual_catalog_edits(
    tmp_path, monkeypatch, command, catalog_path
):
    import gettext
    import sys

    from babel.messages.pofile import read_po

    path = Path(__file__).resolve().parents[1] / "scripts/translations.py"
    spec = importlib.util.spec_from_file_location("translations_bump", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pot = tmp_path / "btclone.pot"
    po = tmp_path / catalog_path.parent.parent.name / "LC_MESSAGES/btclone.po"
    po.parent.mkdir(parents=True)
    pot.write_bytes(module.POT.read_bytes())
    po.write_bytes(catalog_path.read_bytes())
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4rc2"\n', encoding="utf-8"
    )
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "POT", pot)
    monkeypatch.setattr(module, "LOCALE", tmp_path)
    monkeypatch.setattr(sys, "argv", ["translations.py", command])
    original = po.read_bytes()
    assert module.main() == 0
    if command == "compile":
        with po.with_suffix(".mo").open("rb") as stream:
            runtime = gettext.GNUTranslations(stream)
        assert runtime.info()["project-id-version"] == "btClone 2.3.4rc2"
        from catalog_helpers import CatalogTranslation

        assert runtime.gettext("Preferences") == CatalogTranslation(
            po.parent.parent.name
        ).gettext("Preferences")
        assert po.read_bytes() == original
    else:
        with (pot if command == "extract" else po).open("rb") as stream:
            catalog = read_po(stream)
        assert catalog.version == "2.3.4rc2"


@pytest.mark.parametrize(
    "catalog_path", CATALOG_PATHS, ids=lambda p: p.parent.parent.name
)
def test_every_compiled_catalog_matches_its_source(catalog_path):
    import gettext

    catalog = translations.validate(translations.POT, catalog_path)
    with catalog_path.with_suffix(".mo").open("rb") as stream:
        runtime = gettext.GNUTranslations(stream)
    for message in catalog:
        if not message.id:
            continue
        if isinstance(message.id, tuple):
            seen = set()
            for count in range(0, 1001):
                index = runtime.plural(count)
                assert 0 <= index < catalog.num_plurals
                seen.add(index)
                actual = (
                    runtime.npgettext(message.context, *message.id, count)
                    if message.context
                    else runtime.ngettext(*message.id, count)
                )
                assert actual == message.string[index], (message.id, count)
            assert seen == set(range(catalog.num_plurals))
        else:
            actual = (
                runtime.pgettext(message.context, message.id)
                if message.context
                else runtime.gettext(message.id)
            )
            assert actual == message.string, message.id
