"""Localized documentation selection and Windows shell error handling."""

import os

import pytest

from btclone.infrastructure.documentation import open_document


@pytest.mark.parametrize(
    ("language", "german_available", "attempts"),
    [
        ("de", True, ["de"]),
        ("de_AT", True, ["de"]),
        ("de", False, ["de", "en"]),
        ("fr", True, ["en"]),
    ],
)
def test_changelog_opens_in_the_ui_language_with_english_fallback(
    tmp_path, monkeypatch, language, german_available, attempts
):
    german = tmp_path / "changelog-de.html"
    opened = []

    def startfile(path):
        opened.append(path)
        if path == german and not german_available:
            raise FileNotFoundError(path)

    monkeypatch.setattr(os, "startfile", startfile)
    open_document(tmp_path, "changelog", language)
    assert opened == [tmp_path / f"changelog-{code}.html" for code in attempts]


def test_changelog_surfaces_windows_shell_failure(tmp_path, monkeypatch):
    def startfile(path):
        assert path == tmp_path / "changelog-de.html"
        raise OSError("No HTML association")

    monkeypatch.setattr(os, "startfile", startfile)
    with pytest.raises(OSError, match="No HTML association"):
        open_document(tmp_path, "changelog", "de")
