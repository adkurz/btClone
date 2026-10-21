"""Localized editable key names must round-trip to portable settings values."""

import pytest

from btclone.domain.hotkeys import SPECIAL_KEYS, Hotkey
from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.hotkey_text import HotkeyText


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("key", [*SPECIAL_KEYS, "F1", "F24", "C", "0", "VK_BA"])
def test_all_displayed_keys_roundtrip(language, key):
    labels = HotkeyText(Translation(language).gettext)
    hotkey = Hotkey.parse("CTRL+SHIFT+ALT+WIN+" + key)
    displayed = labels.format(hotkey)
    assert labels.parse(displayed) == hotkey
    assert labels.parse(" + ".join(displayed.lower().split("+"))) == hotkey
    assert labels.parse(str(hotkey)) == hotkey
    assert str(hotkey) == "CTRL+SHIFT+ALT+WIN+" + key


@pytest.mark.parametrize(
    "language, expected",
    [
        (Language.ENGLISH, "Ctrl+Shift+Alt+Win+Page Up"),
        (Language.GERMAN, "Strg+Umschalt+Alt+Win+Bild auf"),
    ],
)
def test_names_follow_application_language(language, expected):
    labels = HotkeyText(Translation(language).gettext)
    assert labels.format(Hotkey.parse("CTRL+SHIFT+ALT+WIN+PAGEUP")) == expected


@pytest.mark.parametrize(
    "value",
    [
        "Strg+Ctrl+C",
        "Umschalt+Shift+C",
        "Strg+Bild auf+Entf",
        "Strg++Entf",
        "Entf",
        "Strg+F12",
        "Strg+Unknown",
        "Strg+" + "C" * 101,
    ],
)
def test_localized_input_retains_validation(value):
    labels = HotkeyText(Translation(Language.GERMAN).gettext)
    with pytest.raises(ValueError):
        labels.parse(value)


def test_missing_catalog_uses_parseable_english_names(tmp_path):
    translation = Translation(Language.GERMAN, directory=tmp_path)
    assert translation.catalog_failed
    labels = HotkeyText(translation.gettext)
    hotkey = Hotkey.parse("CTRL+SHIFT+DELETE")
    assert labels.format(hotkey) == "Ctrl+Shift+Delete"
    assert labels.parse(labels.format(hotkey)) == hotkey
