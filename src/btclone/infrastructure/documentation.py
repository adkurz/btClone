"""Open bundled offline documentation through the Windows HTML association."""

import os
import sys
from pathlib import Path
from typing import Literal

import pythoncom

type Document = Literal["manual", "changelog"]


def documentation_directory() -> Path:
    """Find the HTML generated for the installer or the source checkout."""
    if getattr(sys, "frozen", False):
        bundle = getattr(sys, "_MEIPASS", None)
        if not bundle:
            raise FileNotFoundError("The application resource directory is unavailable")
        return Path(bundle) / "docs"
    return Path(__file__).resolve().parents[3] / "target" / "documentation"


def open_document(directory: Path, document: Document, language: str) -> None:
    """Open the HTML file for the UI language or fall back to English."""
    base_language = language.replace("_", "-").split("-", 1)[0].lower()
    path = directory / f"{document}-en.html"
    if base_language == "de":
        localized = directory / f"{document}-de.html"
        if localized.is_file():
            path = localized
    if not path.is_file():
        raise FileNotFoundError(path)

    # ShellExecute may activate an association handler that requires an STA.
    try:
        pythoncom.CoInitializeEx(
            pythoncom.COINIT_APARTMENTTHREADED | pythoncom.COINIT_DISABLE_OLE1DDE
        )
    except pythoncom.com_error as exc:
        raise OSError("Could not initialize the Windows shell thread") from exc
    try:
        os.startfile(path)
    finally:
        pythoncom.CoUninitialize()
