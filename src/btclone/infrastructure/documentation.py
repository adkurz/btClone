"""Open bundled offline documentation through the Windows HTML association."""

import os
from pathlib import Path
from typing import Literal


def open_document(
    directory: Path, document: Literal["manual", "changelog"], language: str
) -> None:
    """Use the German document when available and English as the fallback."""
    base_language = language.replace("_", "-").split("-", 1)[0].lower()
    if base_language == "de":
        try:
            os.startfile(directory / f"{document}-de.html")
        except FileNotFoundError:
            # A partial installation can still have the English document.
            pass
        else:
            return
    os.startfile(directory / f"{document}-en.html")
