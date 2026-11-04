"""Directory-only Windows shell requests with no configuration reads or writes."""

import pytest

from btclone.domain.models import Issue
from btclone.infrastructure.config_location import open_configuration_folder


def test_open_parent_of_missing_configuration_without_reading_or_creating(
    tmp_path, monkeypatch
):
    folder = tmp_path / "Unicode ü & percent % folder"
    folder.mkdir()
    source = folder / "missing.conf"
    calls = []
    monkeypatch.setattr("os.startfile", lambda *args: calls.append(args))
    assert open_configuration_folder(str(source)) == Issue.NONE
    assert calls == [(str(folder), "explore")]
    assert not source.exists()


@pytest.mark.parametrize("path", ["relative.conf", "missing/parent/config.conf"])
def test_reject_relative_paths_without_shell_access(path, monkeypatch):
    monkeypatch.setattr(
        "os.startfile", lambda *args: pytest.fail("Unexpected shell request")
    )
    assert open_configuration_folder(path) == Issue.PATH


def test_missing_parent_is_not_created(tmp_path, monkeypatch):
    source = tmp_path / "absent" / "config.conf"
    monkeypatch.setattr(
        "os.startfile", lambda *args: pytest.fail("Unexpected shell request")
    )
    assert open_configuration_folder(str(source)) == Issue.PATH
    assert not source.parent.exists()


def test_shell_failure_returns_only_safe_issue(tmp_path, monkeypatch):
    def denied(*args):
        raise OSError("Sensitive system exception must not be displayed")

    monkeypatch.setattr("os.startfile", denied)
    assert open_configuration_folder(str(tmp_path / "config.conf")) == Issue.PATH
