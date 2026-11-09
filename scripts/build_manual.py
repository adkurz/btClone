"""Render the German user manual as an offline browser document."""

import re
from pathlib import Path

from markdown import Markdown
from markdown.extensions.toc import TocExtension, slugify_unicode


def build_manual(source: Path, destination: Path) -> None:
    """Render the manual and generate its contents from section headings."""
    parser = Markdown(
        extensions=[
            "tables",
            "fenced_code",
            TocExtension(
                marker="<!-- TOC -->",
                title="Inhalt",
                toc_depth="2-2",
                slugify=slugify_unicode,
            ),
        ],
        output_format="html",
    )
    # Keep raw HTML in the Markdown source inert.
    parser.preprocessors.deregister("html_block")
    parser.inlinePatterns.deregister("html")
    body = parser.convert(source.read_text(encoding="utf-8"))
    heading = re.match(r"<h1\b[^>]*>(.*?)</h1>", body, flags=re.DOTALL)
    if heading is None:
        raise ValueError("The user manual must start with a level-one heading")
    title = re.sub(r"<[^>]+>", "", heading[1])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        f"""<!doctype html>
<html lang="de">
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
