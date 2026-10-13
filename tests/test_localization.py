import importlib.util
import struct
from pathlib import Path

import pytest

from rclone_manager.domain.models import Language
from rclone_manager.infrastructure.localization import Translation, resolve_language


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
    catalog = path / "rclone_manager.mo"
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
    catalog = path / "rclone_manager.mo"
    catalog.write_bytes(content)
    translation = Translation(Language.GERMAN, tmp_path)
    assert translation.catalog_failed and translation.language == "en"
    assert translation.gettext("Preferences") == "Preferences"
    assert catalog.read_bytes() == content


def test_catalog_validator_rejects_untranslated_and_placeholders(tmp_path):
    from babel.messages.pofile import read_po, write_po

    path = Path(__file__).resolve().parents[1] / "scripts" / "translations.py"
    spec = importlib.util.spec_from_file_location("translations", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.validate()
    with module.PO.open("rb") as stream:
        catalog = read_po(stream, locale="de")
    message = catalog.get("Safe diagnostic code: %(code)s")
    for value in ("", "Diagnose: %(wrong)s"):
        message.string = value
        candidate = tmp_path / "invalid.po"
        with candidate.open("wb") as stream:
            write_po(stream, catalog)
        with pytest.raises(ValueError):
            module.validate(catalog_path=candidate)
