import importlib.util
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


def test_corrupt_catalog(tmp_path):
    path = tmp_path / "de" / "LC_MESSAGES"
    path.mkdir(parents=True)
    (path / "rclone_manager.mo").write_bytes(b"broken")
    assert Translation(Language.GERMAN, tmp_path).catalog_failed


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
