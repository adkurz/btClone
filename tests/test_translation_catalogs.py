"""New locales join the same gate without editing a supported-language list."""

import gettext
import sys

import pytest
from babel.messages.catalog import Catalog
from babel.messages.pofile import read_po, write_po
from catalog_helpers import translations

# Hand-written count-to-form expectations, independent of the loaded MO rule.
# Form indices follow the fixture catalogs' gettext ordering (not CLDR names).
PLURAL_EXPECTATIONS = {
    "ja": {0: (0, 1, 2, 100)},
    "pl": {
        0: (1,),
        1: (2, 3, 4, 22, 24, 102, 104, 122),
        2: (0, 5, 11, 12, 14, 21, 25, 100, 101, 112, 114),
    },
    "fr_CA": {0: (0, 1), 1: (1_000_000, 2_000_000), 2: (2, 3, 100, 1_000_001)},
    "ar": {
        0: (0,),
        1: (1,),
        2: (2,),
        3: (3, 10, 103, 110),
        4: (11, 99, 111, 199),
        5: (100, 101, 102, 200),
    },
}


@pytest.fixture
def catalogs(tmp_path, monkeypatch):
    source = tmp_path / "src"
    source.mkdir()
    (source / "messages.py").write_text(
        '_("Safe diagnostic code: %(code)s")\n'
        'ngettext("%(count)s file", "%(count)s files", count)\n'
        'pgettext("menu", "Open")\n',
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4"\n', encoding="utf-8"
    )
    root = tmp_path / "locale"
    root.mkdir()
    monkeypatch.setattr(translations, "ROOT", tmp_path)
    monkeypatch.setattr(translations, "SOURCE", source)
    monkeypatch.setattr(translations, "LOCALE", root)
    monkeypatch.setattr(translations, "POT", root / "btclone.pot")
    template = translations.extracted()
    with translations.POT.open("wb") as stream:
        write_po(stream, template)
    for language in ("ja", "pl", "fr_CA", "ar"):
        catalog = Catalog(locale=language, fuzzy=False)
        for item in template:
            if item.id:
                value = (
                    tuple(
                        f"{language}: %(count)s form {n}"
                        for n in range(catalog.num_plurals)
                    )
                    if isinstance(item.id, tuple)
                    else f"{language}: {item.id}"
                )
                catalog.add(item.id, value, context=item.context, flags=item.flags)
        path = root / language / "LC_MESSAGES/btclone.po"
        path.parent.mkdir(parents=True)
        with path.open("wb") as stream:
            write_po(stream, catalog)
    return root


@pytest.mark.parametrize("command", ["check", "compile", "update"])
def test_commands_discover_all_catalogs_and_locale_plural_rules(
    catalogs, monkeypatch, command
):
    monkeypatch.setattr(sys, "argv", ["translations.py", command])
    assert translations.main() == 0
    paths = translations.catalog_paths(catalogs)
    assert [path.parent.parent.name for path in paths] == ["ar", "fr_CA", "ja", "pl"]
    for path in paths:
        catalog = translations.validate(translations.POT, path)
        if command == "compile":
            with path.with_suffix(".mo").open("rb") as stream:
                runtime = gettext.GNUTranslations(stream)
            assert runtime.pgettext("menu", "Open") == f"{catalog.locale}: Open"
            for expected_form, counts in PLURAL_EXPECTATIONS[
                str(catalog.locale)
            ].items():
                for count in counts:
                    assert (
                        runtime.ngettext("%(count)s file", "%(count)s files", count)
                        == f"{catalog.locale}: %(count)s form {expected_form}"
                    ), (
                        catalog.locale,
                        count,
                        expected_form,
                    )


@pytest.mark.parametrize("language", ["ja", "pl", "fr_CA", "ar"])
@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "untranslated",
        "fuzzy",
        "placeholder",
        "plural-count",
        "plural-rule",
        "plural-syntax",
        "plural-empty",
        "header",
    ],
)
def test_new_catalog_errors_fail_the_gate_without_compiling_anything(
    catalogs, monkeypatch, capsys, language, damage
):
    path = catalogs / language / "LC_MESSAGES/btclone.po"
    with path.open("rb") as stream:
        catalog = read_po(stream, locale=language)
    message = catalog.get("Safe diagnostic code: %(code)s")
    if damage == "missing":
        catalog.delete(message.id)
    elif damage == "untranslated":
        message.string = ""
    elif damage == "fuzzy":
        message.flags.add("fuzzy")
    elif damage == "placeholder":
        message.string = "%(wrong)s"
    elif damage == "plural-count":
        catalog._num_plurals = catalog.num_plurals + 1
    elif damage == "plural-rule":
        catalog._plural_expr = "0" if language != "ja" else "n != 1"
    elif damage == "plural-syntax":
        catalog._plural_expr = "n ???"
    elif damage == "plural-empty":
        catalog.get(("%(count)s file", "%(count)s files")).string = tuple(
            "" for _ in range(catalog.num_plurals)
        )
    else:
        catalog.fuzzy = True
    with path.open("wb") as stream:
        write_po(stream, catalog)
    monkeypatch.setattr(sys, "argv", ["translations.py", "compile"])
    assert translations.main() == 1
    assert language in capsys.readouterr().err
    assert not list(catalogs.rglob("*.mo"))


def test_no_catalogs_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="No translation catalogs"):
        translations.catalog_paths(tmp_path)


def test_equivalent_plural_expressions_are_accepted(catalogs):
    for path in translations.catalog_paths(catalogs):
        with path.open("rb") as stream:
            catalog = read_po(stream, locale=path.parent.parent.name)
        catalog._plural_expr = f"({catalog.plural_expr})"
        with path.open("wb") as stream:
            write_po(stream, catalog)
        translations.validate(translations.POT, path)


def test_unknown_locale_fails_with_diagnostic(catalogs, monkeypatch, capsys):
    (catalogs / "pl").rename(catalogs / "zz_ZZ")
    monkeypatch.setattr(sys, "argv", ["translations.py", "check"])
    assert translations.main() == 1
    assert "zz_ZZ" in capsys.readouterr().err
