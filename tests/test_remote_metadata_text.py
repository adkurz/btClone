"""Metadata localization preserves live option identity and falls back per message."""

import gettext
import importlib.util
from io import BytesIO
from pathlib import Path

import pytest
from babel.messages.catalog import Catalog
from babel.messages.mofile import write_mo
from babel.messages.pofile import write_po

from btclone.domain.models import Language
from btclone.domain.remotes import Option, Provider
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.remote_metadata_text import RemoteMetadataText

spec = importlib.util.spec_from_file_location(
    "rclone_translations",
    Path(__file__).resolve().parents[1] / "scripts/rclone_translations.py",
)
rclone_translations = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rclone_translations)


def test_context_and_original_text_control_lookup():
    option = Option(
        "mode", "Live help", examples=(("fast", "Example help"),), provider="variant"
    )
    other_variant = Option("mode", "", examples=(("fast", ""),))
    provider = Provider("fixture", "Description", (option, other_variant))
    catalog = rclone_translations.metadata_catalog((provider,))
    messages = {
        ("fixture/description", "Description"): "Provider display",
        ("option/label", "mode"): "Generic label",
        ("fixture/mode/label/'variant'", "mode"): "Specific label",
        ("fixture/mode/help/'variant'", "Live help"): "Localized help",
        ("fixture/mode/choice/''/'fast'", "fast"): "Unrelated variant",
        ("fixture/mode/choice/'variant'/'fast'", "fast"): "Choice display",
        ("fixture/mode/example/'variant'/'fast'", "Example help"): "Example display",
    }
    for (context, source), display in messages.items():
        message = catalog.get(source, context)
        assert message is not None
        message.string = display
    data = BytesIO()
    write_mo(data, catalog)
    data.seek(0)
    runtime = gettext.GNUTranslations(data)
    metadata = RemoteMetadataText("fixture", runtime)
    assert metadata.description(provider) == "Provider display"
    assert metadata.label(option) == "Specific label"
    assert metadata.help(option) == "Localized help"
    assert metadata.example_label(option, "fast") == "Choice display"
    assert (
        metadata.example_label(Option("mode", "", provider="variant"), "fast") == "fast"
    )
    assert metadata.example_label(other_variant, "fast") == "Unrelated variant"
    assert metadata.example_help(option, "fast", "Example help") == "Example display"
    assert option.validate("fast") == "fast"

    other = RemoteMetadataText("unknown", runtime)
    assert other.label(option) == "Generic label"
    assert other.description(provider) == provider.description
    assert other.example_label(option, "fast") == "fast"
    assert (
        metadata.help(Option("mode", "Changed help", provider="variant"))
        == "Changed help"
    )
    assert metadata.example_help(option, "fast", "New help") == "New help"
    assert metadata.label(Option("new_option", "")) == "new_option"


def test_export_excludes_defaults_and_secret_examples():
    option = Option(
        "secret_field",
        "Public option help",
        default="private-default",
        password=True,
        examples=(("private-example", "Private explanation"),),
    )
    catalog = rclone_translations.metadata_catalog(
        (Provider("fixture", "", (option,)),)
    )
    assert {message.id for message in catalog if message.id} == {
        "secret_field",
        "Public option help",
    }


def test_invalid_translation_rejected_but_missing_message_allowed(tmp_path):
    path = tmp_path / "de/LC_MESSAGES/rclone_options.po"
    path.parent.mkdir(parents=True)
    catalog = Catalog(locale="de", fuzzy=False)
    catalog.add("Untranslated", context="fixture/description")
    message = catalog.add(
        "Public value: %(value)s", "Wert: %(wrong)s", context="fixture/opt/help"
    )
    with path.open("wb") as stream:
        write_po(stream, catalog)
    with pytest.raises(ValueError, match="fixture/opt/help"):
        rclone_translations.validate(path)
    message.string = "Wert: %(value)s"
    with path.open("wb") as stream:
        write_po(stream, catalog)
    assert rclone_translations.validate(path).get("Untranslated", "fixture/description")


def test_damaged_upstream_catalog_leaves_german_ui_active(tmp_path):
    resources = Path(__file__).resolve().parents[1] / "src/btclone/resources/locale"
    de = tmp_path / "de/LC_MESSAGES"
    de.mkdir(parents=True)
    (de / "btclone.mo").write_bytes(
        (resources / "de/LC_MESSAGES/btclone.mo").read_bytes()
    )
    (de / "rclone_options.mo").write_bytes(b"invalid")
    en = tmp_path / "en/LC_MESSAGES"
    en.mkdir(parents=True)
    catalog = Catalog(locale="en", fuzzy=False)
    catalog.add("mode", "English mode", context="option/label")
    with (en / "rclone_options.mo").open("wb") as stream:
        write_mo(stream, catalog)
    translation = Translation(Language.GERMAN, tmp_path)
    assert not translation.catalog_failed
    assert translation.language == "de"
    assert (
        translation.remote_metadata("fixture").label(Option("mode", ""))
        == "English mode"
    )
