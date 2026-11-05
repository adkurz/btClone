"""Extract public rclone metadata or check and compile its sparse gettext catalogs."""

import argparse
import json
import sys
from pathlib import Path
from threading import Event

from babel.messages.catalog import Catalog
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Provider
from btclone.infrastructure.provider_metadata import providers
from btclone.infrastructure.remote_metadata_text import (
    COMMON_LABEL,
    DOMAIN,
    option_context,
)

ROOT = Path(__file__).resolve().parents[1]
LOCALE = ROOT / "src/btclone/resources/locale"


def extracted(executable: Path) -> Catalog:
    """Use a config-free, bounded probe and the same metadata parser as the UI."""
    from btclone.infrastructure.process import run_probe

    if not executable.is_absolute() or not executable.is_file():
        raise ValueError("Select an existing rclone executable by absolute path.")
    raw = run_probe(
        executable,
        ("config", "providers", "--config", "NUL", "--ask-password=false"),
        Event(),
        output_limit=16 * 1024 * 1024,
        failure=Issue.REMOTE_METADATA,
    )
    # The command returns a bare array. The authenticated RC route wraps it.
    return metadata_catalog(providers({"providers": json.loads(raw)}))


def metadata_catalog(backends: tuple[Provider, ...]) -> Catalog:
    """Include exact source help and canonical values as contextual message IDs."""
    catalog = Catalog(project="btClone rclone options", fuzzy=False)
    for backend in backends:
        if backend.description:
            catalog.add(backend.description, context=f"{backend.name}/description")
        for option in backend.options:
            catalog.add(option.name, context=COMMON_LABEL)
            catalog.add(
                option.name, context=option_context(backend.name, option, "label")
            )
            if option.help:
                catalog.add(
                    option.help, context=option_context(backend.name, option, "help")
                )
            if not option.secret:
                for value, source in option.examples:
                    if value:
                        catalog.add(
                            value,
                            context=option_context(
                                backend.name, option, "choice", value
                            ),
                        )
                    if source:
                        catalog.add(
                            source,
                            context=option_context(
                                backend.name, option, "example", value
                            ),
                        )
    return catalog


def catalog_paths(root: Path) -> tuple[Path, ...]:
    """Discover every maintained rclone catalog while requiring baseline locales."""
    paths = tuple(sorted(root.glob(f"*/LC_MESSAGES/{DOMAIN}.po")))
    required = {root / lang / "LC_MESSAGES" / f"{DOMAIN}.po" for lang in ("en", "de")}
    if not required.issubset(paths):
        raise ValueError("Missing English or German rclone option catalog.")
    return paths


def validate(path: Path) -> Catalog:
    language = path.parent.parent.name
    with path.open("rb") as stream:
        catalog = read_po(stream, locale=language, abort_invalid=True)
    if catalog.fuzzy:
        raise ValueError(f"{path}: fuzzy catalog header")
    for message in catalog:
        if not message.id:
            continue
        if not message.context or not isinstance(message.id, str):
            raise ValueError(f"{path}: expected a contextual singular message")
        if message.fuzzy:
            raise ValueError(f"{path}: fuzzy translation for {message.context}")
        if message.string:
            failures = message.check(catalog)
            if failures:
                raise ValueError(f"{path}: {message.context}: {failures}")
    return catalog


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser(
        "extract", help="Export a POT from an explicit rclone executable"
    )
    extract.add_argument("--rclone", type=Path, required=True)
    extract.add_argument("--output", type=Path, required=True)
    commands.add_parser("check")
    commands.add_parser("compile")
    args = parser.parse_args()
    try:
        if args.command == "extract":
            catalog = extracted(args.rclone)
            with args.output.open("wb") as stream:
                write_po(stream, catalog, sort_output=True)
            print(f"Extracted {len(catalog)} public rclone messages to {args.output}")
        else:
            catalogs = [(path, validate(path)) for path in catalog_paths(LOCALE)]
            for path, catalog in catalogs:
                if args.command == "compile":
                    with path.with_suffix(".mo").open("wb") as stream:
                        write_mo(stream, catalog)
                print(
                    f"{path.parent.parent.name} rclone catalog: {len(catalog)} messages ({args.command})"
                )
        return 0
    except (OSError, ValueError, LookupError, OperationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
