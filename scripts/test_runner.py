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
from test_windows_resources import (
    COMBINED_DRIVE_GROUPS,
    DRIVES,
    DRIVES_PER_POOL,
    WINDOWS_RESOURCES,
    pool_compatible,
)

ROOT = Path(__file__).resolve().parents[1]


def validated_plan(data: dict) -> tuple[list[str], list[str], dict[str, str]]:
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
    resources = data.get("resources", {})
    if not isinstance(resources, dict) or any(
        not isinstance(resource, str) or resource not in WINDOWS_RESOURCES
        for resource in resources.values()
    ):
        raise ValueError("Invalid Windows resource assignments")
    if set(resources) - set(all_tests) or set(resources) & set(parallel):
        raise ValueError("Inconsistent Windows resource assignments")
    return all_tests, parallel, resources


def validate_completed(expected: list[str], completed: dict) -> None:
    """A green exit alone cannot establish completeness after partitioning."""
    if (
        not isinstance(completed, dict)
        or set(completed) != set(expected)
        or any(type(count) is not int or count != 1 for count in completed.values())
    ):
        raise ValueError("Missing, unexpected or repeated test completion")


def available_drive_pools(
    workers: int, *, combined_groups: set[str]
) -> dict[str, tuple[str, ...]]:
    """Use a snapshot of free letters, leaving actual reservation to WinFsp tests."""
    from btclone.domain.models import OperationError
    from btclone.infrastructure.mount_targets import free_drive_letters

    try:
        letters = free_drive_letters()[::-1]
    except OperationError:
        return {}
    # Leave capacity for desktop/OAuth and ordinary integration cases.
    count = min(3, workers - 1, len(letters) // DRIVES_PER_POOL)
    if count < 2:
        return {}
    pools = {
        f"drive-pool-{index + 1}": letters[
            index * DRIVES_PER_POOL : (index + 1) * DRIVES_PER_POOL
        ]
        for index in range(count)
    }
    remaining = letters[count * DRIVES_PER_POOL :]
    for group in COMBINED_DRIVE_GROUPS.values():
        if group in combined_groups and len(remaining) >= DRIVES_PER_POOL:
            pools[group] = remaining[:DRIVES_PER_POOL]
            remaining = remaining[DRIVES_PER_POOL:]
    return pools


def partition_drives(
    resources: dict[str, str], workers: int, durations: dict[str, float]
) -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    pool_cases = [
        node
        for node, resource in resources.items()
        if resource == DRIVES and pool_compatible(node)
    ]
    combined = {
        node: COMBINED_DRIVE_GROUPS[resource]
        for node, resource in resources.items()
        if resource in COMBINED_DRIVE_GROUPS
    }
    ordinary = {
        node: group for node, group in resources.items() if node not in combined
    }
    combined_groups = set(combined.values())
    if workers < 3 or len(pool_cases) < 2:
        return ordinary, {}
    pools = available_drive_pools(
        min(workers, len(pool_cases) + 1), combined_groups=combined_groups
    )
    if not pools:
        return ordinary, {}
    assigned = {node: group for node, group in ordinary.items() if group != DRIVES}
    work = dict.fromkeys(
        (group for group in pools if group not in combined_groups), 0.0
    )
    assigned.update({node: group for node, group in combined.items() if group in pools})
    fallback = max(durations.values(), default=0.0)
    for node in longest_first(pool_cases, durations):
        group = min(work, key=work.__getitem__)
        assigned[node] = group
        work[group] += max(1.0, durations.get(node, fallback))
    return assigned, pools


def interleave_test_modules(nodes: list[str]) -> list[str]:
    """Spread each module's cases across the parallel phase in collection order."""
    modules: dict[str, list[str]] = {}
    for node in nodes:
        modules.setdefault(node.partition("::")[0], []).append(node)
    positions = [
        ((index + 0.5) / len(cases), node)
        for cases in modules.values()
        for index, node in enumerate(cases)
    ]
    return [node for _, node in sorted(positions, key=lambda case: case[0])]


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
    all_tests, parallel, resources = validated_plan(
        json.loads(plan_path.read_text(encoding="utf-8"))
    )
    durations = (
        recent_durations(ROOT) if workers > 1 and (parallel or resources) else {}
    )
    resources, drive_pools = partition_drives(resources, workers, durations)
    lanes: dict[str, list[str]] = {}
    for node in all_tests:
        if node in resources:
            lanes.setdefault(resources[node], []).append(node)
    slots = len(parallel) + len(lanes)
    concurrent = workers > 1 and slots > 0
    if concurrent:
        resource_first = sorted(
            lanes.values(),
            key=lambda nodes: sum(durations.get(node, 1.0) for node in nodes),
            reverse=True,
        )
        # Spread related independent cases across the resource groups' workload.
        independent_order = (
            interleave_test_modules(parallel)
            if lanes
            else longest_first(parallel, durations)
        )
        parallel_order = [
            *(node for nodes in resource_first for node in nodes),
            *independent_order,
        ]
        parallel_set = set(parallel_order)
        groups = [
            ("parallel", parallel_order, min(workers, slots)),
            ("serial", [node for node in all_tests if node not in parallel_set], 1),
        ]
    else:
        groups = [("serial", all_tests, 1)]
    timed_nodes = resources if lanes else parallel
    print(
        f"Selected {len(all_tests)} tests: "
        + ", ".join(
            f"{name}={len(nodes)} ({processes} process(es))"
            for name, nodes, processes in groups
            if nodes
        )
        + f"; {sum(node in durations for node in timed_nodes)} parallel timing hints.",
        flush=True,
    )
    if concurrent and resources:
        print(
            "Exclusive Windows resources: "
            + ", ".join(f"{name}={len(nodes)}" for name, nodes in lanes.items()),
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
        scheduling = ["--dist=load", "--maxschedchunk=1"]
        if processes > 1 and resources:
            assignments = directory / "parallel-resources.json"
            assignments.write_text(
                json.dumps({"groups": resources, "drive_pools": drive_pools}, indent=2),
                encoding="utf-8",
            )
            scheduling = [
                "--dist=loadgroup",
                "--no-loadscope-reorder",
                "--gate-resources",
                str(assignments),
            ]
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
                *scheduling,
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
            {
                "tests": len(all_tests),
                "parallel": len(parallel_order) if concurrent else 0,
            },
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
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=7)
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
