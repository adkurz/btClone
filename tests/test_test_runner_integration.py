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
    shutil.copyfile(
        ROOT / "scripts/pytest_gate.py", tmp_path / "scripts/pytest_gate.py"
    )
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
