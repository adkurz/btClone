"""Render the user manuals and changelogs as offline browser documents."""

import re
from pathlib import Path

from markdown import Markdown
from markdown.extensions.toc import TocExtension, slugify_unicode

CONTENTS_TITLES = {"en": "Contents", "de": "Inhalt"}
BUNDLED_DOCUMENTS = tuple(
    (f"{document}-{language}", language)
    for document in ("manual", "changelog")
    for language in CONTENTS_TITLES
)


def build_document(source: Path, destination: Path, *, language: str) -> None:
    """Render a localized HTML document with an optional table of contents."""
    contents_title = CONTENTS_TITLES[language]
    parser = Markdown(
        extensions=[
            "tables",
            "fenced_code",
            TocExtension(
                title=contents_title,
                toc_depth="2-2",
                slugify=slugify_unicode,
            ),
        ],
        output_format="html",
    )
    # Keep raw HTML in the Markdown source inert.
    parser.preprocessors.deregister("html_block")
    parser.inlinePatterns.deregister("html")
    markdown = source.read_text(encoding="utf-8")
    # The Markdown heading is replaced by the generated contents title in HTML.
    body = parser.convert(markdown.replace(f"## {contents_title}\n\n[TOC]", "[TOC]", 1))
    heading = re.match(r"<h1\b[^>]*>(.*?)</h1>", body, flags=re.DOTALL)
    if heading is None:
        raise ValueError(f"{source.name} must start with a level-one heading")
    title = re.sub(r"<[^>]+>", "", heading[1])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        f"""<!doctype html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="script-src 'none'; object-src 'none'">
<title>{title}</title>
<style>
:root {{ color-scheme: light dark; font-family: system-ui, sans-serif; }}
body {{ max-width: 70ch; margin: auto; padding: 1rem; line-height: 1.6; }}
a:focus-visible {{ outline: 0.15rem solid Highlight; outline-offset: 0.15rem; }}
table {{ border-collapse: collapse; }}
th, td {{ padding: 0.35rem 0.6rem; border: 1px solid GrayText; text-align: start; }}
code {{ overflow-wrap: anywhere; }}
</style>
</head>
<body>
<main>
{body}</main>
</body>
</html>
""",
        encoding="utf-8",
    )


def build_documentation(source: Path, destination: Path) -> None:
    """Render the same manual and changelog files for source and installer use."""
    for name, language in BUNDLED_DOCUMENTS:
        build_document(
            source / f"{name}.md", destination / f"{name}.html", language=language
        )


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    destination = root / "target" / "documentation"
    build_documentation(root / "docs", destination)
    print(f"HTML documentation written to {destination}")
