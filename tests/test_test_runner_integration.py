"""Exercise actual pytest workers, coverage merging and subprocess tracing."""

import json
import shutil

import pytest
from test_test_runner import ROOT, load_script

pytestmark = pytest.mark.integration

SAMPLE = """def mode(value):
    if value == "plain":
        return "plain"
    return "encrypted"

def serial_only():
    return "serial"

def child_only():
    return "child"

def never_executed():
    return "uncovered"
"""

PARALLEL = """from pathlib import Path
import pytest
import sample

@pytest.mark.integration
@pytest.mark.parametrize("value", [pytest.param("plain", id="plain label ü"), "encrypted"])
def test_real_crud_modes_sources(value):
    assert sample.mode(value) == value
    Path("done-" + value).touch()

@pytest.mark.integration
def test_new_unreviewed():
    assert Path("done-plain").exists() and Path("done-encrypted").exists()

@pytest.mark.native
@pytest.mark.integration
def test_preserve_secrets_and_block_dependent_mutations():
    assert Path("done-plain").exists() and Path("done-encrypted").exists()
"""

SERIAL = """from pathlib import Path
import subprocess
import sys
import sample

def test_serial():
    assert Path("done-plain").exists() and Path("done-encrypted").exists()
    assert sample.serial_only() == "serial"
    subprocess.run([sys.executable, "-c", "import sample; assert sample.child_only() == 'child'"], check=True, timeout=15)
    Path("serial-completed").touch()
"""


@pytest.fixture
def miniature(tmp_path, monkeypatch):
    runner = load_script("test_runner")
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    (tmp_path / "scripts").mkdir()
    for module in ("pytest_gate.py", "test_resources.py", "test_windows_resources.py"):
        shutil.copyfile(ROOT / "scripts" / module, tmp_path / "scripts" / module)
    (tmp_path / "tests").mkdir()
    (tmp_path / "sample.py").write_text(SAMPLE, encoding="utf-8")
    (tmp_path / "tests/test_remotes.py").write_text(PARALLEL, encoding="utf-8")
    (tmp_path / "tests/test_serial.py").write_text(SERIAL, encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        'markers = ["integration: isolated external processes", "native: GUI"]\n'
        '[tool.coverage.run]\nsource = ["sample"]\npatch = ["subprocess"]\n',
        encoding="utf-8",
    )
    # Invalid old data would crash --cov-append if isolation ever regressed.
    for name in (".coverage", "coverage.xml", "target/coverage.json"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("previous evidence", encoding="utf-8")
    return runner, tmp_path


def test_actual_workers_serial_partition_and_child_coverage_are_combined(miniature):
    runner, root = miniature
    report = root / "evidence"
    assert runner.main(["--coverage", "--report-dir", str(report)]) == 0
    summary = json.loads((report / "complete.json").read_text())
    assert summary == {"tests": 5, "parallel": 2}
    assert (root / "serial-completed").exists()
    measured = json.loads((report / "coverage.json").read_text())
    executed = measured["files"]["sample.py"]["executed_lines"]
    for statement in (
        'return "plain"',
        'return "encrypted"',
        'return "serial"',
        'return "child"',
    ):
        line = next(
            i
            for i, text in enumerate(SAMPLE.splitlines(), 1)
            if text.strip() == statement
        )
        assert line in executed
    uncovered = next(
        i
        for i, text in enumerate(SAMPLE.splitlines(), 1)
        if text.strip() == 'return "uncovered"'
    )
    assert uncovered not in executed
    assert (root / "target/coverage.json").read_bytes() == (
        report / "coverage.json"
    ).read_bytes()
    assert (root / ".coverage").read_bytes() == (report / ".coverage").read_bytes()


def test_actual_quick_selection_ignores_inherited_filters_workers_and_coverage(
    miniature, monkeypatch
):
    runner, root = miniature
    (root / "tests/test_serial.py").write_text(
        "def test_serial():\n    assert True\n", encoding="utf-8"
    )
    (root / "tests/test_native.py").write_text(
        'import pytest\n@pytest.mark.native\ndef test_excluded():\n    pytest.fail("native must not run in quick selection")\n',
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "PYTEST_ADDOPTS",
        "-k never_selected -n 8 --cov=sample --cov-report=xml:unwanted.xml",
    )
    report = root / "evidence"
    assert runner.main(["--quick", "--report-dir", str(report)]) == 0
    assert json.loads((report / "complete.json").read_text()) == {
        "tests": 1,
        "parallel": 0,
    }
    assert not (root / "unwanted.xml").exists()
    assert not (report / ".coverage").exists()
    for name in (".coverage", "coverage.xml", "target/coverage.json"):
        assert (root / name).read_text() == "previous evidence"


@pytest.mark.parametrize("failure", ["collection", "worker"])
def test_actual_collection_or_worker_failure_never_runs_remaining_group_or_reports(
    miniature, failure
):
    runner, root = miniature
    path = root / "tests/test_remotes.py"
    path.write_text(
        "syntax error !"
        if failure == "collection"
        else PARALLEL.replace("assert sample.mode(value) == value", "assert False"),
        encoding="utf-8",
    )
    report = root / "evidence"
    assert runner.main(["--coverage", "--report-dir", str(report)]) != 0
    assert not (root / "serial-completed").exists()
    assert not (report / "coverage.json").exists()
    assert not (report / "complete.json").exists()
    for name in (".coverage", "coverage.xml", "target/coverage.json"):
        assert (root / name).read_text() == "previous evidence"


@pytest.mark.parametrize("keep_going", [False, True])
def test_actual_worker_crash_stops_without_restarting_or_publishing(
    miniature, keep_going
):
    runner, root = miniature
    (root / "tests/test_remotes.py").write_text(
        PARALLEL.replace(
            "assert sample.mode(value) == value", "import os; os._exit(91)"
        ),
        encoding="utf-8",
    )
    report = root / "crash-evidence"
    args = ["--coverage", "--report-dir", str(report)]
    if keep_going:
        args.append("--keep-going")
    assert runner.main(args) != 0
    assert not (root / "serial-completed").exists()
    assert not (report / "coverage.json").exists()
    assert not (report / "complete.json").exists()
    for name in (".coverage", "coverage.xml", "target/coverage.json"):
        assert (root / name).read_text() == "previous evidence"


@pytest.mark.parametrize("keep_going", [False, True])
def test_actual_fail_fast_and_explicit_diagnostic_mode(miniature, keep_going):
    runner, root = miniature
    (root / "tests/test_serial.py").write_text(
        "from pathlib import Path\n"
        "def test_first():\n    assert False\n"
        "def test_second():\n    Path('continued-after-failure').touch()\n",
        encoding="utf-8",
    )
    report = root / "failed-evidence"
    args = ["--coverage", "--report-dir", str(report)]
    if keep_going:
        args.append("--keep-going")
    assert runner.main(args) != 0
    assert (root / "continued-after-failure").exists() == keep_going
    assert not (report / "complete.json").exists()
    assert not (report / "coverage.json").exists()
    for name in (".coverage", "coverage.xml", "target/coverage.json"):
        assert (root / name).read_text() == "previous evidence"


def test_actual_diagnostic_mode_runs_serial_after_parallel_failure(miniature):
    runner, root = miniature
    marker = '    Path("done-" + value).touch()'
    (root / "tests/test_remotes.py").write_text(
        PARALLEL.replace(marker, marker + '\n    assert value != "plain"'),
        encoding="utf-8",
    )
    report = root / "failed-evidence"
    assert runner.main(["--coverage", "--keep-going", "--report-dir", str(report)]) == 1
    assert (root / "serial-completed").exists()
    assert not (report / "complete.json").exists()
    assert not (report / "coverage.json").exists()
    for name in (".coverage", "coverage.xml", "target/coverage.json"):
        assert (root / name).read_text() == "previous evidence"


def test_resource_workers_overlap_and_keep_same_resource_serial(miniature, monkeypatch):
    runner, root = miniature
    monkeypatch.setattr(runner, "longest_first", lambda nodes, durations: nodes[::-1])
    (root / "tests/test_config_rc_validation.py").write_text(
        "import pytest\n"
        "@pytest.mark.integration\n"
        '@pytest.mark.parametrize("case", range(2))\n'
        "def test_malformed_reply_cannot_replace_binding_or_expose_fields(case):\n"
        "    pass\n",
        encoding="utf-8",
    )
    (root / "tests/test_resource_helpers.py").write_text(
        """from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

@contextmanager
def occupy(resource, peer):
    folder = Path(resource)
    folder.mkdir()
    try:
        # Distinct resources must run at the same time. Parameter cases for
        # this resource must never enter while its folder exists.
        Path(resource + "-started").touch()
        until = monotonic() + 15
        while not Path(peer + "-started").exists():
            assert monotonic() < until, f"never overlapped with {peer}"
            sleep(0.01)
        yield
    finally:
        folder.rmdir()
""",
        encoding="utf-8",
    )
    for module, name, marker, resource, peer in (
        (
            "test_config_native",
            "test_native_source_create_export_protection_and_recovery_actions",
            "native",
            "desktop",
            "drives",
        ),
        (
            "test_mounts",
            "test_real_automatic_drive_round_trip",
            "integration",
            "drives",
            "desktop",
        ),
    ):
        (root / f"tests/{module}.py").write_text(
            "import pytest\nfrom time import sleep\nfrom test_resource_helpers import occupy\n"
            f"@pytest.mark.{marker}\n"
            '@pytest.mark.parametrize("case", range(3))\n'
            f"def {name}(case):\n"
            f"    with occupy({resource!r}, {peer!r}):\n"
            "        sleep(0.1)\n",
            encoding="utf-8",
        )
    report = root / "resource-evidence"
    assert runner.main(["--coverage", "--report-dir", str(report)]) == 0
    assert (root / "serial-completed").exists()
    plan = json.loads((report / "plan.json").read_text())
    assert len(plan["resources"]) == 6
    assert set(plan["resources"].values()) == {"desktop", "drives"}
    run_order = (report / "parallel.txt").read_text(encoding="utf-8").splitlines()
    cases = plan["parallel"]
    assert run_order[6:] == [cases[0], cases[2], cases[1], cases[3]]
    assert json.loads((report / "complete.json").read_text()) == {
        "tests": 13,
        "parallel": 10,
    }


def test_resource_worker_stops_its_queued_tests_after_peer_failure(miniature):
    runner, root = miniature
    (root / "tests/test_mounts.py").write_text(
        """from pathlib import Path
from time import monotonic, sleep
import pytest

@pytest.mark.integration
@pytest.mark.parametrize("case", range(5))
def test_real_automatic_drive_round_trip(case, pytestconfig):
    assert case == 0, "queued resource case started after a peer failed"
    Path("drive-started").touch()
    signal = Path(pytestconfig.getoption("--gate-resources")).with_name("parallel-stop")
    until = monotonic() + 15
    while not signal.exists():
        assert monotonic() < until, "peer failure did not signal resource worker"
        sleep(0.01)
    Path("drive-finished").touch()
""",
        encoding="utf-8",
    )
    (root / "tests/test_remotes.py").write_text(
        """from pathlib import Path
from time import monotonic, sleep
import pytest

@pytest.mark.integration
def test_real_crud_modes_sources():
    until = monotonic() + 15
    while not Path("drive-started").exists():
        assert monotonic() < until
        sleep(0.01)
    pytest.fail("peer failure")
""",
        encoding="utf-8",
    )
    report = root / "failed-resource"
    assert runner.main(["--coverage", "--report-dir", str(report)]) != 0
    assert (root / "drive-finished").exists()
    results = json.loads((report / "parallel-results.json").read_text())
    assert len(results) == 2
    assert not (root / "serial-completed").exists()
    assert not (report / "coverage.json").exists()
    assert not (report / "complete.json").exists()


def test_drive_pools_are_disjoint_during_real_worker_execution(miniature, monkeypatch):
    runner, root = miniature
    pools = {
        "drive-pool-1": ("Z:", "Y:"),
        "drive-pool-2": ("X:", "W:"),
        "oauth": ("V:", "U:"),
        "desktop": ("T:", "S:"),
    }
    monkeypatch.setattr(
        runner, "available_drive_pools", lambda workers, *, combined_groups: pools
    )
    infrastructure = root / "btclone/infrastructure"
    infrastructure.mkdir(parents=True)
    (infrastructure.parent / "__init__.py").touch()
    (infrastructure / "__init__.py").touch()
    (infrastructure / "mount_targets.py").write_text(
        'def automatic_drive_candidates():\n    return ("all letters",)\n',
        encoding="utf-8",
    )
    (root / "tests/test_mount_outages_integration.py").write_text(
        """from pathlib import Path
from time import monotonic, sleep
from btclone.infrastructure.mount_targets import automatic_drive_candidates
from btclone.infrastructure import mount_targets
import pytest

@pytest.mark.integration
@pytest.mark.parametrize("case", range(4))
def test_live_backend_outage_never_restarts_or_discards_writes(case):
    group = mount_targets.automatic_drive_candidates()
    assert group in {("Z:", "Y:"), ("X:", "W:")}
    folder = Path(group[0][0])
    folder.mkdir()
    try:
        folder.with_name(f"{case}-pool").write_text(group[0])
        peer = "X:" if group[0] == "Z:" else "Z:"
        until = monotonic() + 15
        while not any(path.read_text() == peer for path in Path().glob("*-pool")):
            assert monotonic() < until, "the other drive pool did not start"
            sleep(0.01)
    finally:
        folder.rmdir()
    # Only the callable looked up in the production module is patched.
    assert automatic_drive_candidates() == ("all letters",)
""",
        encoding="utf-8",
    )
    (root / "tests/test_mounts.py").write_text(
        """from pathlib import Path
from btclone.infrastructure import mount_targets
import pytest

@pytest.mark.integration
def test_real_automatic_drive_round_trip():
    assert mount_targets.automatic_drive_candidates() == ("all letters",)
    assert len(list(Path().glob("*-pool"))) == 4
""",
        encoding="utf-8",
    )
    (root / "tests/test_remote_oauth.py").write_text(
        """from btclone.infrastructure import mount_targets
import pytest

@pytest.mark.integration
def test_create_oauth_remote_with_active_mounts():
    assert mount_targets.automatic_drive_candidates() == ("V:", "U:")

@pytest.mark.integration
def test_real_oauth_candidate_complete_reauthorize():
    assert mount_targets.automatic_drive_candidates() == ("all letters",)
""",
        encoding="utf-8",
    )
    (root / "tests/test_mount_activity_native.py").write_text(
        """from btclone.infrastructure import mount_targets
import pytest

@pytest.mark.native
def test_background_faults_persist_once_without_recovery_loss():
    assert mount_targets.automatic_drive_candidates() == ("T:", "S:")
""",
        encoding="utf-8",
    )
    (root / "tests/test_config_native.py").write_text(
        """from btclone.infrastructure import mount_targets
import pytest

@pytest.mark.native
def test_native_source_create_export_protection_and_recovery_actions():
    assert mount_targets.automatic_drive_candidates() == ("all letters",)
""",
        encoding="utf-8",
    )
    report = root / "drive-pool-evidence"
    assert runner.main(["--report-dir", str(report)]) == 0
    schedule = json.loads((report / "parallel-resources.json").read_text())
    assert schedule["drive_pools"] == {
        group: list(letters) for group, letters in pools.items()
    }
    assert set(schedule["groups"].values()) == set(pools)
    assert json.loads((report / "complete.json").read_text()) == {
        "tests": 14,
        "parallel": 10,
    }
