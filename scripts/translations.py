"""Extract, validate and compile the single source of gettext translations."""

import argparse
import ast
import sys
import tomllib
from pathlib import Path

from babel.messages.catalog import Catalog
from babel.messages.extract import extract_from_dir
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "btclone"
LOCALE = SOURCE / "resources" / "locale"
POT = LOCALE / "btclone.pot"
PO = LOCALE / "de" / "LC_MESSAGES" / "btclone.po"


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


def validate(template: Path = POT, catalog_path: Path = PO) -> Catalog:
    with template.open("rb") as stream:
        template_catalog = read_po(stream)
    with catalog_path.open("rb") as stream:
        catalog = read_po(stream, locale="de", abort_invalid=True)
    current = extracted()
    expected = {(item.id, item.context) for item in current if item.id}
    actual = {(item.id, item.context) for item in template_catalog if item.id}
    if expected != actual:
        raise ValueError("Extraction drift: run extract and update the German catalog")
    translated = {(item.id, item.context) for item in catalog if item.id}
    if expected != translated:
        raise ValueError("German catalog does not match the extracted messages")
    if catalog.fuzzy or catalog.num_plurals != 2:
        raise ValueError("Invalid or fuzzy German catalog header/plural rule")
    for message in catalog:
        if not message.id:
            continue
        values = (
            message.string if isinstance(message.string, tuple) else (message.string,)
        )
        if message.fuzzy or not all(values):
            raise ValueError(f"Untranslated/fuzzy message: {message.id}")
        if isinstance(message.id, tuple) and len(values) != catalog.num_plurals:
            raise ValueError(f"Missing plural form: {message.id}")
        failures = message.check(catalog)
        if failures:
            raise ValueError(f"Invalid placeholders/plurals: {message.id}: {failures}")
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
        elif args.command == "update":
            with PO.open("rb") as stream:
                catalog = read_po(stream, locale="de")
            current = extracted()
            catalog.update(current)
            catalog.version = current.version
            with PO.open("wb") as stream:
                write_po(stream, catalog)
        else:
            catalog = validate()
            if args.command == "compile":
                with PO.with_suffix(".mo").open("wb") as stream:
                    write_mo(stream, catalog)
            print(f"German catalog: {len(catalog)} validated messages")
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
