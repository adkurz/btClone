"""Partition/evidence failures must never silently accept an incomplete gate."""

import ast
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
APPROVED = "tests/test_remotes.py::test_real_crud_modes_sources[plain]"
SERIAL = "tests/test_unknown.py::test_serial"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def runner():
    return load_script("test_runner")


@pytest.mark.parametrize(
    "native,integration,expected",
    [(False, True, True), (True, True, False), (False, False, False)],
)
def test_parallel_policy_requires_reviewed_integration_and_excludes_native(
    native, integration, expected
):
    policy = load_script("pytest_gate")
    assert (
        policy.parallel_safe(APPROVED, integration=integration, native=native)
        == expected
    )
    for unknown in (
        SERIAL,
        "tests/test_remotes.py::test_new",
        "tests/test_phase5_oauth.py::test_real_crud_modes_sources",
        "tests/test_remotes.py::SomeClass::test_real_crud_modes_sources",
    ):
        assert not policy.parallel_safe(unknown, integration=True, native=False)


@pytest.mark.parametrize(
    "data",
    [
        None,
        {"all": [], "parallel": []},
        {"all": [APPROVED, APPROVED], "parallel": []},
        {"all": [APPROVED], "parallel": [SERIAL]},
        {"all": [APPROVED], "parallel": [APPROVED, APPROVED]},
        {"all": ["-k skip"], "parallel": []},
        {"all": ["tests/a.py::bad\narg"], "parallel": []},
    ],
)
def test_invalid_inventory_rejected_before_execution(runner, data):
    with pytest.raises(ValueError):
        runner.validated_plan(data)


@pytest.mark.parametrize(
    "completed",
    [{}, {APPROVED: 2}, {APPROVED: True}, {APPROVED: 0}, {APPROVED: 1, SERIAL: 1}, []],
)
def test_missing_duplicate_or_foreign_completion_is_rejected(runner, completed):
    with pytest.raises(ValueError):
        runner.validate_completed([APPROVED], completed)


@pytest.mark.parametrize("workers", [1, 3])
def test_selection_is_complete_disjoint_and_serial_group_has_no_workers(
    runner, tmp_path, monkeypatch, workers
):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k skip --cov=wrong")
    observed = []

    def run(command, **kwargs):
        assert "PYTEST_ADDOPTS" not in kwargs["env"]
        assert kwargs["env"]["COVERAGE_FILE"] == str(tmp_path / ".coverage")
        observed.append(command)
        if "--collect-only" in command:
            Path(command[command.index("--gate-plan") + 1]).write_text(
                json.dumps({"all": [APPROVED, SERIAL], "parallel": [APPROVED]})
            )
        else:
            nodes = Path(command[-1][1:]).read_text().splitlines()
            Path(command[command.index("--gate-results") + 1]).write_text(
                json.dumps(dict.fromkeys(nodes, 1))
            )
            # Serial group and a single independent case need no xdist worker.
            assert command[command.index("-n") + 1] == "0"
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", run)
    assert (
        runner.run_tests(tmp_path, workers=workers, coverage=False, selection=[]) == 0
    )
    assert len(observed) == (2 if workers == 1 else 3)
    assert json.loads((tmp_path / "complete.json").read_text())["tests"] == 2
    assert all("--no-cov" in call for call in observed)


def test_every_parallel_allowlist_entry_is_an_existing_marked_function():
    """Stale/typoed entries must not quietly leave costly matrices serial."""
    policy = load_script("pytest_gate")
    for path, names in policy.PARALLEL_TESTS.items():
        functions = {
            node.name: node
            for node in ast.parse((ROOT / path).read_text(encoding="utf-8")).body
            if isinstance(node, ast.FunctionDef)
        }
        assert len(names) == len(set(names))
        for name in names:
            function = functions[name]
            decorators = [ast.unparse(d) for d in function.decorator_list]
            assert "pytest.mark.integration" in decorators, (path, name)
            assert "pytest.mark.native" not in decorators, (path, name)
            assert policy.parallel_safe(
                f"{path}::{name}[case]", integration=True, native=False
            )
            assert not policy.parallel_safe(
                f"{path}::{name}[case]", integration=True, native=True
            )


@pytest.mark.parametrize(
    "path,name",
    [
        ("tests/test_mounts.py", "test_real_automatic_drive_round_trip"),
        (
            "tests/test_mount_restart.py",
            "test_real_automatic_drive_manager_restart",
        ),
        ("tests/test_phase5_oauth.py", "test_local_oauth"),
        ("tests/test_login_mounts.py", "test_login"),
    ],
)
def test_shared_resource_workflows_remain_serial(path, name):
    assert not load_script("pytest_gate").parallel_safe(
        f"{path}::{name}[case]", integration=True, native=False
    )


@pytest.mark.parametrize("count", [0, 1, 2, 7])
@pytest.mark.parametrize("keep_going", [False, True])
def test_bounded_workers_timing_order_and_fail_fast(
    runner, tmp_path, monkeypatch, count, keep_going
):
    nodes = [
        f"tests/test_remotes.py::test_real_crud_modes_sources[{n}]"
        for n in range(count)
    ]
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(
        runner,
        "recent_durations",
        lambda root: dict(zip(nodes, range(count), strict=True)),
    )
    calls = []

    def run(command, **kwargs):
        if "--collect-only" in command:
            Path(command[command.index("--gate-plan") + 1]).write_text(
                json.dumps({"all": [SERIAL, *nodes], "parallel": nodes})
            )
        else:
            selected = Path(command[-1][1:]).read_text().splitlines()
            processes = int(command[command.index("-n") + 1])
            if SERIAL in selected:
                assert selected == [SERIAL] and processes == 0
            else:
                assert selected == list(reversed(nodes))
                assert processes == (min(6, count) if count > 1 else 0)
                assert "--maxschedchunk=1" in command
            assert ("--maxfail=0" if keep_going else "--maxfail=1") in command
            Path(command[command.index("--gate-results") + 1]).write_text(
                json.dumps(dict.fromkeys(selected, 1))
            )
            calls.extend(selected)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", run)
    assert (
        runner.run_tests(
            tmp_path, workers=6, coverage=False, selection=[], keep_going=keep_going
        )
        == 0
    )
    assert set(calls) == {SERIAL, *nodes} and len(calls) == count + 1


@pytest.mark.parametrize(
    "failure",
    [
        "collection",
        "test",
        "missing",
        "duplicate",
        "collection_missing",
        "coverage_report",
    ],
)
def test_failure_never_publishes_stale_coverage(runner, tmp_path, monkeypatch, failure):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    previous = tmp_path / "target/coverage.json"
    previous.parent.mkdir()
    previous.write_text("retained previous evidence")
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if "--collect-only" in command:
            if failure == "collection":
                return SimpleNamespace(returncode=2)
            if failure != "collection_missing":
                Path(command[command.index("--gate-plan") + 1]).write_text(
                    json.dumps({"all": [APPROVED], "parallel": [APPROVED]})
                )
        elif "--gate-results" in command:
            if failure == "test":
                return SimpleNamespace(returncode=1)
            count = 2 if failure == "duplicate" else 1
            completed = {} if failure == "missing" else {APPROVED: count}
            Path(command[command.index("--gate-results") + 1]).write_text(
                json.dumps(completed)
            )
        else:
            assert failure == "coverage_report"
            return SimpleNamespace(returncode=3)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", run)
    assert runner.main(["--coverage"]) != 0
    assert previous.read_text() == "retained previous evidence"
    if failure != "coverage_report":
        assert not any("coverage" in call and "report" in call for call in commands)


@pytest.mark.parametrize(
    "args",
    [
        ["--workers", "0"],
        ["--workers", "9"],
        ["--quick", "--coverage"],
        ["--quick", "--tests", "tests/a.py"],
    ],
)
def test_runner_rejects_conflicting_options(runner, args):
    with pytest.raises(SystemExit) as error:
        runner.main(args)
    assert error.value.code == 2


def test_existing_report_directory_is_never_reused(runner, tmp_path):
    assert runner.main(["--report-dir", str(tmp_path)]) == 1
