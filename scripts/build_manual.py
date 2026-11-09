"""Render the German user manual as an offline browser document."""

import re
from html import escape
from pathlib import Path

from markdown_it import MarkdownIt


def build_manual(source: Path, destination: Path) -> None:
    """Preserve the Markdown table of contents and provide semantic HTML."""
    parser = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = parser.parse(source.read_text(encoding="utf-8"))
    if not tokens or tokens[0].tag != "h1":
        raise ValueError("The user manual must start with a level-one heading")
    title = tokens[1].content
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            heading = tokens[index + 1].content.lower()
            anchor = re.sub(r"[^\w -]", "", heading).replace(" ", "-")
            token.attrSet("id", anchor)
    body = parser.renderer.render(tokens, parser.options, {})
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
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
