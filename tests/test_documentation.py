"""Localized documentation selection and Windows shell error handling."""

import os

import pytest

from btclone.infrastructure.documentation import open_document


@pytest.mark.parametrize(
    ("language", "german_available", "expected"),
    [
        ("de", True, "de"),
        ("de_AT", True, "de"),
        ("de", False, "en"),
        ("en", True, "en"),
        ("fr", True, "en"),
    ],
)
@pytest.mark.parametrize("document", ["manual", "changelog"])
def test_document_opens_in_the_ui_language_with_english_fallback(
    tmp_path, monkeypatch, document, language, german_available, expected
):
    (tmp_path / f"{document}-en.html").touch()
    if german_available:
        (tmp_path / f"{document}-de.html").touch()
    opened = []
    monkeypatch.setattr(os, "startfile", opened.append)
    open_document(tmp_path, document, language)
    assert opened == [tmp_path / f"{document}-{expected}.html"]


def test_changelog_surfaces_windows_shell_failure(tmp_path, monkeypatch):
    (tmp_path / "changelog-de.html").touch()
    (tmp_path / "changelog-en.html").touch()

    def startfile(path):
        assert path == tmp_path / "changelog-de.html"
        raise OSError("No HTML association")

    monkeypatch.setattr(os, "startfile", startfile)
    with pytest.raises(OSError, match="No HTML association"):
        open_document(tmp_path, "changelog", "de")
