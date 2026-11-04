"""Exercise the production root in independent source processes, including restart."""

import json
import os
import subprocess
import sys

import pytest


@pytest.mark.native
@pytest.mark.parametrize("language", ["en"])
def test_real_entrypoint_without_rclone_and_without_keyring(workspace, language):
    environment = dict(os.environ, PATH="")
    for _ in range(2):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "from btclone.main import main; import sys; "
                "result=main(); assert not any(m.startswith('keyring') for m in sys.modules); "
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
    # Corrupt settings fail before the CLI language override is applied. Keep
    # this early startup-error workflow English on German Windows hosts too.
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import locale; locale.getlocale=lambda *args: ('en_US', 'UTF-8'); "
            "import btclone.main as m; "
            "errors=[]; m.show_error=lambda *args: errors.append(args); "
            "result=m.main(); assert result==1; assert errors; "
            "assert 'safely' in errors[0][2]",
            "--state-dir",
            str(workspace),
            "--language",
            "en",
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
        "--language",
        "en",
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
@pytest.mark.parametrize("language", ["en"])
def test_entrypoint_preserves_legacy_unknown_installation_without_resuming(
    workspace, language
):
    from legacy_installation_helpers import create_legacy_journal

    path = create_legacy_journal(workspace, run_payload='{"stage":"unknown"}')
    staging = workspace / "legacy-staging"
    staging.mkdir()
    marker = staging / "retained-evidence"
    marker.write_bytes(b"old installer staging")
    maintenance = workspace / "maintenance.sqlite3"
    maintenance.write_bytes(b"historical maintenance evidence")
    before = path.read_bytes()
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
    assert path.read_bytes() == before
    assert marker.read_bytes() == b"old installer staging"
    assert maintenance.read_bytes() == b"historical maintenance evidence"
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
