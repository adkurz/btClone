"""Extract, validate and compile the single source of gettext translations."""

import argparse
import ast
import gettext
import sys
import tomllib
from pathlib import Path

from babel.core import UnknownLocaleError
from babel.messages.catalog import Catalog
from babel.messages.extract import extract_from_dir
from babel.messages.mofile import write_mo
from babel.messages.plurals import get_plural
from babel.messages.pofile import read_po, write_po

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "btclone"
LOCALE = SOURCE / "resources" / "locale"
POT = LOCALE / "btclone.pot"


def catalog_paths(directory: Path = LOCALE) -> tuple[Path, ...]:
    """Discover every application source catalog, including newly added locales."""
    paths = tuple(sorted(directory.glob("*/LC_MESSAGES/btclone.po")))
    if not paths:
        raise ValueError(f"No translation catalogs found in {directory}")
    return paths


def extracted() -> Catalog:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    catalog = Catalog(project="btClone", version=project["project"]["version"])
    for name, line, message, comments, context in extract_from_dir(
        str(SOURCE),
        method_map=[("**.py", "python")],
        options_map={"**.py": {"encoding": "utf-8"}},
    ):
        catalog.add(
            message, locations=[(name, line)], auto_comments=comments, context=context
        )
    return catalog


def validate(template: Path, catalog_path: Path) -> Catalog:
    language = catalog_path.parent.parent.name
    with template.open("rb") as stream:
        template_catalog = read_po(stream)
    with catalog_path.open("rb") as stream:
        catalog = read_po(stream, locale=language, abort_invalid=True)
    current = extracted()
    expected = {(item.id, item.context) for item in current if item.id}
    actual = {(item.id, item.context) for item in template_catalog if item.id}
    if expected != actual:
        raise ValueError("Extraction drift: run extract and update the catalogs")
    translated = {(item.id, item.context) for item in catalog if item.id}
    if expected != translated:
        raise ValueError(f"{language}: catalog does not match the extracted messages")
    plural = get_plural(language)
    if catalog.fuzzy or catalog.num_plurals != plural.num_plurals:
        raise ValueError(f"{language}: invalid or fuzzy catalog header/plural rule")
    # Validate the actual gettext expression as well as its declared form count.
    # Locale rules differ (e.g. one Japanese and three Polish forms).
    counts = (
        *range(1001),
        *(
            10**power + offset
            for power in range(4, 10)
            for offset in (0, 1, 2, 10, 11, 20, 21, 99)
        ),
    )
    try:
        actual_plural = gettext.c2py(catalog.plural_expr)
        expected_plural = gettext.c2py(plural.plural_expr)
        # Compare behavior rather than formula spelling: gettext catalogs may use
        # equivalent expressions with different spacing or parentheses.
        matches = all(
            actual_plural(count) == expected_plural(count) for count in counts
        )
    except (ValueError, ArithmeticError) as exc:
        raise ValueError(f"{language}: invalid plural rule: {exc}") from exc
    if not matches:
        raise ValueError(f"{language}: plural rule does not match the locale")
    for message in catalog:
        if not message.id:
            continue
        values = (
            message.string if isinstance(message.string, tuple) else (message.string,)
        )
        if message.fuzzy or not all(values):
            raise ValueError(f"{language}: untranslated/fuzzy message: {message.id}")
        if isinstance(message.id, tuple) and len(values) != catalog.num_plurals:
            raise ValueError(f"{language}: missing plural form: {message.id}")
        failures = message.check(catalog)
        if failures:
            raise ValueError(
                f"{language}: invalid placeholders/plurals: {message.id}: {failures}"
            )
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if (
                    name in {"_", "ngettext", "pgettext"}
                    and node.args
                    and not isinstance(node.args[0], ast.Constant)
                ):
                    raise ValueError(f"Nonliteral translation at {path}:{node.lineno}")
    # Headers in saved PO/POT files may predate a version-only project bump.
    # Runtime catalogs always carry the current TOML version without requiring
    # a manual edit or changing any translated message.
    catalog.version = current.version
    return catalog


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("extract", "update", "check", "compile"))
    args = parser.parse_args()
    try:
        if args.command == "extract":
            with POT.open("wb") as stream:
                write_po(stream, extracted())
        else:
            paths = catalog_paths(LOCALE)
            # Validate all catalogs before writing any compiled resources.
            catalogs = []
            for path in paths:
                if args.command == "update":
                    with path.open("rb") as stream:
                        catalog = read_po(stream, locale=path.parent.parent.name)
                    current = extracted()
                    catalog.update(current)
                    catalog.version = current.version
                else:
                    catalog = validate(POT, path)
                catalogs.append((path, catalog))
            for path, catalog in catalogs:
                if args.command == "update":
                    with path.open("wb") as stream:
                        write_po(stream, catalog)
                elif args.command == "compile":
                    with path.with_suffix(".mo").open("wb") as stream:
                        write_mo(stream, catalog)
                print(
                    f"{path.parent.parent.name} catalog: {len(catalog)} messages ({args.command})"
                )
        return 0
    except (OSError, ValueError, UnknownLocaleError, ArithmeticError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
