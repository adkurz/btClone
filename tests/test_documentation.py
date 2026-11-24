"""Localized documentation selection and Windows shell error handling."""

import os
import sys
from unittest.mock import Mock

import pytest
import pythoncom
import winerror

from btclone.infrastructure.documentation import documentation_directory, open_document


def test_frozen_documentation_requires_a_resource_directory(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)

    with pytest.raises(FileNotFoundError):
        documentation_directory()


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


def test_document_does_not_launch_when_shell_apartment_initialization_fails(
    tmp_path, monkeypatch
):
    (tmp_path / "manual-en.html").touch()
    failure = pythoncom.com_error(winerror.RPC_E_CHANGED_MODE, "", None, None)
    initialize = Mock(side_effect=failure)
    uninitialize = Mock()
    launch = Mock()
    monkeypatch.setattr(pythoncom, "CoInitializeEx", initialize)
    monkeypatch.setattr(pythoncom, "CoUninitialize", uninitialize)
    monkeypatch.setattr(os, "startfile", launch)

    with pytest.raises(OSError) as caught:
        open_document(tmp_path, "manual", "en")

    assert caught.value.__cause__ is failure
    initialize.assert_called_once_with(
        pythoncom.COINIT_APARTMENTTHREADED | pythoncom.COINIT_DISABLE_OLE1DDE
    )
    launch.assert_not_called()
    uninitialize.assert_not_called()
