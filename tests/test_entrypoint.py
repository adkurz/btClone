"""Exercise the production root in independent source processes, including restart."""

import json
import os
import struct
import subprocess
import sys

import pytest


@pytest.mark.native
@pytest.mark.parametrize("language", ["system", "de"])
@pytest.mark.parametrize("content", [b"", struct.pack("<2I", 0x950412DE, 0)])
def test_truncated_catalog_startup_falls_back_and_records_diagnostic(
    workspace, tmp_path, language, content
):
    locale_root = tmp_path / "locale"
    catalog = locale_root / "de" / "LC_MESSAGES" / "btclone.mo"
    catalog.parent.mkdir(parents=True)
    catalog.write_bytes(content)
    # Patch only resource location and system locale in the disposable child.
    # Composition, parser, widgets, discovery, logging and shutdown remain real.
    code = """
import locale
import sys
import wx
from pathlib import Path
from unittest.mock import patch
import btclone.main as entry
import btclone.infrastructure.localization as localization
from btclone.domain.models import Language
original = localization.Translation
root = Path(sys.argv.pop(1))
preference = sys.argv.pop(1)
locale.getlocale = lambda *args: ('de_DE' if preference == 'system' else 'en_US', 'UTF-8')
class IsolatedTranslation(original):
    def __init__(self, preference):
        super().__init__(preference, root)
entry.Translation = IsolatedTranslation
original_frame = entry.MainFrame
frames = []
def frame(translation, language):
    assert translation.language == 'en' and translation.catalog_failed
    value = original_frame(translation, language)
    assert isinstance(value.preferences_window, wx.Dialog)
    assert value.preferences_window.GetParent() == value
    assert value.preferences_window.GetTitle() == 'Preferences'
    assert not value.preferences_window.IsShown()
    assert value.notebook.FindPage(value.preferences_window) == wx.NOT_FOUND
    assert [value.notebook.GetPageText(i) for i in range(value.notebook.GetPageCount())] == ['Remotes', 'Mounts', 'Transfers', 'Overview', 'Activity']
    frames.append(value)
    return value
entry.MainFrame = frame
with patch.object(entry, 'show_error', side_effect=AssertionError('Startup blocked')):
    assert entry.main() == 0
assert len(frames) == 1
assert not any(name.startswith('keyring') for name in sys.modules)
"""
    arguments = [
        sys.executable,
        "-c",
        code,
        str(locale_root),
        language,
        "--state-dir",
        str(workspace),
        "--smoke-seconds",
        "1",
    ]
    if language == "de":
        arguments.extend(("--language", "de"))
    subprocess.run(arguments, check=True, timeout=20)
    records = [
        json.loads(line)
        for line in (workspace / "activity.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert sum(item["code"] == "catalog" for item in records) == 1
    assert any(item["code"] == "discovery" for item in records)
    assert not any(item["code"] == "error" for item in records)
    assert catalog.read_bytes() == content


@pytest.mark.native
@pytest.mark.parametrize("language", ["en", "de"])
def test_real_entrypoint_without_rclone_and_without_keyring(workspace, language):
    environment = dict(os.environ, PATH="")
    for _ in range(2):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "from btclone.main import main; import sys; "
                "result=main(); assert not any(m.startswith('keyring') for m in sys.modules); "
                "assert not {'btclone.infrastructure.download', 'btclone.infrastructure.manifest', "
                "'btclone.infrastructure.installer_trust', 'btclone.trust_helper'} & sys.modules.keys(); "
                "raise SystemExit(result)",
                "--state-dir",
                str(workspace),
                "--language",
                language,
                "--smoke-seconds",
                "1",
            ],
            env=environment,
            check=True,
            timeout=20,
        )
    records = [
        json.loads(line)
        for line in (workspace / "activity.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert sum(item["code"] == "startup" for item in records) == 2
    assert not (workspace / "dependency-installations.sqlite3").exists()
    assert not (workspace / "dependency-staging").exists()
    assert not (workspace / "maintenance.sqlite3").exists()
    assert sum(item["code"] == "discovery" for item in records) == 2
    assert not any(item["code"] in {"error", "catalog"} for item in records)


@pytest.mark.native
def test_corrupt_state_startup_reports_error_and_preserves_bytes(workspace):
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    file = workspace / "settings.sqlite3"
    file.write_bytes(b"corrupt-state-canary")
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import btclone.main as m; "
            "errors=[]; m.show_error=lambda *args: errors.append(args); "
            "result=m.main(); assert result==1; assert errors; "
            "assert 'safely' in errors[0][2] or 'sicher' in errors[0][2]",
            "--state-dir",
            str(workspace),
        ],
        check=True,
        timeout=10,
    )
    assert file.read_bytes() == b"corrupt-state-canary"


@pytest.mark.native
def test_second_production_instance_activates_first(workspace):
    import time

    command = [
        sys.executable,
        "-m",
        "btclone",
        "--state-dir",
        str(workspace),
        "--smoke-seconds",
        "4",
    ]
    first = subprocess.Popen(command)
    try:
        deadline = time.monotonic() + 5
        log = workspace / "activity.jsonl"
        while time.monotonic() < deadline and not log.exists():
            time.sleep(0.05)
        assert log.exists()
        subprocess.run(command, check=True, timeout=8)
        assert first.wait(timeout=10) == 0
        records = [
            json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
        ]
        assert sum(item["code"] == "startup" for item in records) == 1
    finally:
        if first.poll() is None:
            first.kill()
            first.wait(timeout=3)


@pytest.mark.native
@pytest.mark.parametrize("language", ["en", "de"])
def test_entrypoint_preserves_legacy_unknown_installation_without_resuming(
    workspace, language
):
    from dataclasses import replace
    from pathlib import Path

    from test_install_journal import setup

    from btclone.domain.installation import Stage

    store, _, run = setup(workspace)
    store.save_run(replace(run, stage=Stage.UNKNOWN))
    marker = Path(run.directory) / "retained-evidence"
    marker.write_bytes(b"old installer staging")
    maintenance = workspace / "maintenance.sqlite3"
    maintenance.write_bytes(b"historical maintenance evidence")
    before = store.path.read_bytes()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "btclone",
            "--state-dir",
            str(workspace),
            "--language",
            language,
            "--smoke-seconds",
            "1",
        ],
        env=dict(os.environ, PATH=""),
        check=True,
        timeout=20,
    )
    assert store.path.read_bytes() == before
    assert marker.read_bytes() == b"old installer staging"
    assert maintenance.read_bytes() == b"historical maintenance evidence"
    assert store.runs()[0].stage == Stage.UNKNOWN
    records = [
        json.loads(line)
        for line in (workspace / "activity.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert any(item["code"] == "discovery" for item in records)
    assert not any(
        item["code"] in {"installation", "installation_review", "error"}
        for item in records
    )
