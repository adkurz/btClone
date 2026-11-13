"""Run every selected test once, with bounded reviewed parallelism and fresh evidence."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from test_timing import longest_first, recent_durations

ROOT = Path(__file__).resolve().parents[1]


def validated_plan(data: dict) -> tuple[list[str], list[str]]:
    """Reject ambiguous/malformed inventories before executing argument files."""
    if not isinstance(data, dict):
        raise ValueError("Invalid test inventory")
    all_tests, parallel = data["all"], data["parallel"]
    for group in (all_tests, parallel):
        if (
            not isinstance(group, list)
            or any(
                not isinstance(node, str)
                or not node.startswith("tests/")
                or "::" not in node
                or any(char in node for char in "\r\n\0")
                for node in group
            )
            or len(group) != len(set(group))
        ):
            raise ValueError("Invalid or duplicate test IDs")
    if not all_tests or not set(parallel) <= set(all_tests):
        raise ValueError("Empty or inconsistent test inventory")
    return all_tests, parallel


def validate_completed(expected: list[str], completed: dict) -> None:
    """A green exit alone cannot establish completeness after partitioning."""
    if (
        not isinstance(completed, dict)
        or set(completed) != set(expected)
        or any(type(count) is not int or count != 1 for count in completed.values())
    ):
        raise ValueError("Missing, unexpected or repeated test completion")


def run_tests(
    directory: Path,
    *,
    workers: int,
    coverage: bool,
    selection: list[str],
    keep_going: bool = False,
) -> int:
    """Keep each group's data private; publish reports only after all groups pass."""
    environment = os.environ.copy()
    # The runner owns selection, worker count, temp roots and coverage. An
    # inherited -k/-m/--lf/--cov option must not silently weaken or pollute a gate.
    environment.pop("PYTEST_ADDOPTS", None)
    environment["COVERAGE_FILE"] = str(directory / ".coverage")
    environment["COVERAGE_RCFILE"] = str(ROOT / "pyproject.toml")
    commands = []

    def execute(arguments: list[str], *, log: Path | None = None) -> int:
        started = time.monotonic()
        invocation = [sys.executable, *arguments]
        print(subprocess.list2cmdline(invocation), flush=True)
        status = 1
        try:
            if log:
                with log.open("w", encoding="utf-8") as output:
                    status = subprocess.run(
                        invocation,
                        cwd=ROOT,
                        env=environment,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        check=False,
                    ).returncode
                if status:
                    print(log.read_text(encoding="utf-8"), flush=True)
            else:
                status = subprocess.run(
                    invocation, cwd=ROOT, env=environment, check=False
                ).returncode
            return status
        finally:
            elapsed = round(time.monotonic() - started, 3)
            commands.append(
                {"command": arguments, "seconds": elapsed, "exit_code": status}
            )
            (directory / "timings.json").write_text(
                json.dumps(commands, indent=2), encoding="utf-8"
            )
            print(f"Test step finished in {elapsed:.2f}s (exit {status}).", flush=True)

    base = ["-m", "pytest", "-p", "scripts.pytest_gate", "-o", "addopts=", "-n", "0"]
    plan_path = directory / "plan.json"
    code = execute(
        [
            *base,
            "--no-cov",
            "--collect-only",
            "-q",
            "--gate-plan",
            str(plan_path),
            *selection,
        ],
        log=directory / "collection.log",
    )
    if code:
        return code
    all_tests, parallel = validated_plan(
        json.loads(plan_path.read_text(encoding="utf-8"))
    )
    parallel_set = set(parallel)
    durations = recent_durations(ROOT) if workers > 1 and parallel else {}
    groups = (
        [
            (
                "parallel",
                longest_first(parallel, durations),
                min(workers, len(parallel)),
            ),
            ("serial", [node for node in all_tests if node not in parallel_set], 1),
        ]
        if workers > 1
        else [("serial", all_tests, 1)]
    )
    print(
        f"Selected {len(all_tests)} tests: "
        + ", ".join(
            f"{name}={len(nodes)} ({processes} process(es))"
            for name, nodes, processes in groups
            if nodes
        )
        + f"; {sum(node in durations for node in parallel)} parallel timing hints.",
        flush=True,
    )
    completed_all = {}
    failed_code = 0
    for name, nodes, processes in groups:
        if not nodes:
            continue
        arguments_file = directory / f"{name}.txt"
        arguments_file.write_text("\n".join(nodes) + "\n", encoding="utf-8")
        results = directory / f"{name}-results.json"
        options = (
            ["--cov", "--cov-append", "--cov-report="] if coverage else ["--no-cov"]
        )
        code = execute(
            [
                "-m",
                "pytest",
                "-p",
                "scripts.pytest_gate",
                "-o",
                "addopts=",
                "-q",
                "-n",
                str(processes if processes > 1 else 0),
                "--dist=load",
                "--maxschedchunk=1",
                "--max-worker-restart=0",
                "--maxfail=0" if keep_going else "--maxfail=1",
                "--durations=30",
                f"--junitxml={directory / (name + '.xml')}",
                f"--basetemp={directory / (name + '-temp')}",
                "--gate-results",
                str(results),
                *options,
                f"@{arguments_file}",
            ]
        )
        if code and (not keep_going or code != 1):
            return code
        # Only completed test failures are safe to continue diagnosing.
        completed = json.loads(results.read_text(encoding="utf-8"))
        validate_completed(nodes, completed)
        if code:
            failed_code = code
        if completed_all.keys() & completed.keys():
            raise ValueError("Test groups overlap")
        completed_all.update(completed)
    if failed_code:
        return failed_code
    validate_completed(all_tests, completed_all)
    (directory / "complete.json").write_text(
        json.dumps(
            {"tests": len(all_tests), "parallel": len(parallel) if workers > 1 else 0},
            indent=2,
        ),
        encoding="utf-8",
    )
    if coverage:
        # pytest-cov merges worker/subprocess data, then appends the next group
        # into this run's initially absent data file. No historical data is read.
        for arguments in (
            ["-m", "coverage", "report", "--show-missing"],
            ["-m", "coverage", "xml", "-o", str(directory / "coverage.xml")],
            ["-m", "coverage", "json", "-o", str(directory / "coverage.json")],
        ):
            code = execute(arguments)
            if code:
                return code
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=6)
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument(
        "--keep-going",
        action="store_true",
        help="Collect all failures instead of stopping after the first failed test",
    )
    parser.add_argument("--tests", nargs="+")
    parser.add_argument("--report-dir", type=Path)
    args = parser.parse_args(argv)
    if args.quick and (args.coverage or args.tests):
        parser.error("--quick cannot be combined with --coverage or --tests")
    directory = (
        args.report_dir or ROOT / "target" / "test-runs" / uuid4().hex
    ).resolve()
    try:
        directory.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        print(f"Cannot create a fresh test report directory: {exc}", file=sys.stderr)
        return 1
    selection = args.tests or []
    if args.quick:
        selection = ["-m", "not integration and not native"]
    print(f"Test evidence: {directory}", flush=True)
    try:
        code = run_tests(
            directory,
            workers=args.workers,
            coverage=args.coverage,
            selection=selection,
            keep_going=args.keep_going,
        )
        if not code and args.coverage and not args.tests:
            # Preserve established report locations for local consumers. The
            # gate itself checks the fresh report in directory, never this copy.
            for source, target in (
                (".coverage", ROOT / ".coverage"),
                ("coverage.xml", ROOT / "coverage.xml"),
                ("coverage.json", ROOT / "target" / "coverage.json"),
            ):
                shutil.copyfile(directory / source, target)
        return code
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Test evidence rejected: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
