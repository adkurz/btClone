"""Development selection must never silently replace full acceptance checks."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def checker(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/check.py"
    spec = importlib.util.spec_from_file_location("local_quality_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    return module


@pytest.fixture
def invocations(checker, monkeypatch):
    calls = []

    def run(command, *, cwd, check):
        assert cwd == checker.ROOT
        assert check is True
        assert command[:3] == ["uv", "run", "--locked"]
        calls.append(command[3:])

    monkeypatch.setattr(checker.subprocess, "run", run)
    return calls


def test_default_preserves_full_coverage_and_dependency_acceptance(
    checker, invocations, capsys
):
    assert checker.main([]) == 0
    pytest_command = next(
        call for call in invocations if "scripts/test_runner.py" in call
    )
    assert "--coverage" in pytest_command and "--tests" not in pytest_command
    report = Path(pytest_command[pytest_command.index("--report-dir") + 1])
    assert invocations.index(
        [
            "python",
            "scripts/check_coverage.py",
            "--report",
            str(report / "coverage.json"),
        ]
    ) > invocations.index(pytest_command)
    assert pytest_command[pytest_command.index("--workers") + 1] == "6"
    assert invocations[-1] == ["pip-audit", "--skip-editable"]
    assert "Full quality gate passed." in capsys.readouterr().out


def test_failed_full_suite_cannot_accept_stale_coverage(checker, monkeypatch, capsys):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "scripts/test_runner.py" in command:
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(checker.subprocess, "run", run)
    assert checker.main([]) == 1
    assert "scripts/test_runner.py" in calls[-1]
    assert not any("scripts/check_coverage.py" in command for command in calls)
    assert "passed" not in capsys.readouterr().out


def test_quick_checks_exclude_expensive_layers_and_preserve_static_checks(
    checker, invocations, capsys
):
    assert checker.main(["--quick"]) == 0
    tests = [call for call in invocations if "scripts/test_runner.py" in call]
    assert len(tests) == 1 and "--quick" in tests[0]
    assert "--coverage" not in tests[0] and "--tests" not in tests[0]
    for required in (
        ["ruff", "check", "."],
        ["ruff", "format", "--check", "."],
        ["mypy"],
        ["python", "scripts/rclone_policy.py"],
        ["python", "scripts/translations.py", "check"],
        ["python", "scripts/translations.py", "compile"],
        ["bandit", "-r", "src", "-ll"],
    ):
        assert required in invocations
    assert not any("--cov" in call or "pip-audit" in call for call in invocations)
    assert not any("scripts/check_coverage.py" in call for call in invocations)
    assert "Full coverage, dependency audit and acceptance checks remain required" in (
        capsys.readouterr().out
    )


def test_explicit_tests_include_native_and_integration_without_marker_filter(
    checker, invocations
):
    nodes = [
        "tests/test_remote_native.py",
        "tests/test_remotes.py::test_real_crud_modes_sources[explicit_path-plaintext]",
    ]
    assert checker.main(["--quick", "--tests", *nodes]) == 0
    tests = [call for call in invocations if "scripts/test_runner.py" in call]
    assert len(tests) == 2
    assert tests[1][tests[1].index("--tests") + 1 :] == nodes
    assert "--quick" not in tests[1] and "--coverage" not in tests[1]


@pytest.mark.parametrize("focused", [False, True])
def test_failed_or_empty_test_selection_stops_checks_and_returns_exit_code(
    checker, monkeypatch, capsys, focused
):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "scripts/test_runner.py" in command and (
            not focused or "--tests" in command
        ):
            raise subprocess.CalledProcessError(5, command)

    monkeypatch.setattr(checker.subprocess, "run", run)
    args = ["--quick", "--tests", "tests/test_remotes.py"] if focused else ["--quick"]
    assert checker.main(args) == 5
    assert "scripts/test_runner.py" in calls[-1]
    output = capsys.readouterr()
    assert "passed" not in output.out
    assert "exit 5" in output.err


@pytest.mark.parametrize(
    "arguments",
    [
        ["--tests", "tests/test_remotes.py"],
        ["--quick", "--tests"],
        ["--quik"],
        ["--workers", "0"],
        ["--workers", "9"],
    ],
)
def test_invalid_cli_fails_before_running_checks(checker, invocations, arguments):
    with pytest.raises(SystemExit) as error:
        checker.main(arguments)
    assert error.value.code == 2
    assert not invocations


def test_serial_override_and_step_timings_include_failure(checker, monkeypatch):
    def run(command, **kwargs):
        if "scripts/test_runner.py" in command:
            assert command[command.index("--workers") + 1] == "1"
            raise subprocess.CalledProcessError(7, command)

    monkeypatch.setattr(checker.subprocess, "run", run)
    assert checker.main(["--workers", "1"]) == 7
    (path,) = checker.ROOT.glob("target/checks/*/timings.json")
    timings = json.loads(path.read_text())
    assert timings[-1]["exit_code"] == 7
    assert all(item["seconds"] >= 0 for item in timings)
    assert len(timings) == len(checker.STATIC_COMMANDS) + 1


def test_keep_going_is_forwarded_to_both_test_steps(checker, invocations):
    assert (
        checker.main(["--quick", "--keep-going", "--tests", "tests/test_remotes.py"])
        == 0
    )
    runners = [call for call in invocations if "scripts/test_runner.py" in call]
    assert len(runners) == 2 and all("--keep-going" in call for call in runners)


@pytest.mark.parametrize(
    "error,code", [(OSError("missing executable"), 1), (KeyboardInterrupt(), 130)]
)
def test_unavailable_or_interrupted_check_records_failure(
    checker, monkeypatch, error, code
):
    def run(*args, **kwargs):
        raise error

    monkeypatch.setattr(checker.subprocess, "run", run)
    assert checker.main([]) == code
    (path,) = checker.ROOT.glob("target/checks/*/timings.json")
    assert json.loads(path.read_text())[0]["exit_code"] == code


@pytest.mark.parametrize("quick", [False, True])
def test_type_failure_stops_before_tests_and_preserves_failure(
    checker, monkeypatch, quick
):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[-1] == "mypy":
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(checker.subprocess, "run", run)
    assert checker.main(["--quick"] if quick else []) == 1
    assert calls[-1] == ["uv", "run", "--locked", "mypy"]
    assert not any("scripts/test_runner.py" in command for command in calls)
