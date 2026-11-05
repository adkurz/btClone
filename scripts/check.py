"""Run locked development checks or the full quality gate; stop on failure."""

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
STATIC_COMMANDS = (
    ("ruff", "check", "."),
    ("ruff", "format", "--check", "."),
    ("mypy",),
    ("python", "scripts/translations.py", "check"),
    ("python", "scripts/translations.py", "compile"),
    ("python", "scripts/rclone_translations.py", "check"),
    ("python", "scripts/rclone_translations.py", "compile"),
)


def main(argv: Sequence[str] | None = None) -> int:
    """Keep full acceptance as the default; explicitly select faster feedback."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run static/catalog/security checks and tests excluding integration/native; no coverage or dependency audit",
    )
    parser.add_argument(
        "--tests",
        nargs="+",
        metavar="TEST",
        help="With --quick, also run these pytest files or node IDs without marker exclusions",
    )
    parser.add_argument(
        "--workers",
        type=int,
        choices=range(1, 9),
        default=6,
        help="Processes for reviewed independent integration tests (default: 6); 1 runs everything serially",
    )
    parser.add_argument(
        "--keep-going",
        action="store_true",
        help="Run remaining tests after a failure for diagnostics; never accept a failed run",
    )
    args = parser.parse_args(argv)
    if args.tests and not args.quick:
        parser.error("--tests requires --quick; omit both for the full quality gate")

    directory = ROOT / "target" / "checks" / uuid4().hex
    directory.mkdir(parents=True)
    runner = ("python", "scripts/test_runner.py", "--workers", str(args.workers))
    if args.keep_going:
        runner = (*runner, "--keep-going")
    commands = (
        *STATIC_COMMANDS,
        (*runner, "--coverage", "--report-dir", str(directory / "full")),
        (
            "python",
            "scripts/check_coverage.py",
            "--report",
            str(directory / "full/coverage.json"),
        ),
        ("bandit", "-r", "src", "-ll"),
        ("pip-audit", "--skip-editable"),
    )
    if args.quick:
        focused = (
            (
                (
                    *runner,
                    "--report-dir",
                    str(directory / "focused"),
                    "--tests",
                    *args.tests,
                ),
            )
            if args.tests
            else ()
        )
        commands = (
            *STATIC_COMMANDS,
            (*runner, "--quick", "--report-dir", str(directory / "quick")),
            *focused,
            ("bandit", "-r", "src", "-ll"),
        )
    print("Quick development checks" if args.quick else "Full quality gate", flush=True)
    print(f"Check evidence: {directory}", flush=True)
    timings = []
    for command in commands:
        invocation = ["uv", "run", "--locked", *command]
        print(subprocess.list2cmdline(invocation), flush=True)
        started = time.monotonic()
        status = 0
        try:
            subprocess.run(invocation, cwd=ROOT, check=True)
        except subprocess.CalledProcessError as exc:
            status = exc.returncode
            print(f"Check failed (exit {exc.returncode}); stopping.", file=sys.stderr)
            return exc.returncode
        except (OSError, KeyboardInterrupt) as exc:
            status = 130 if isinstance(exc, KeyboardInterrupt) else 1
            print(f"Check interrupted or unavailable: {exc}", file=sys.stderr)
            return status
        finally:
            elapsed = round(time.monotonic() - started, 3)
            timings.append(
                {"command": command, "seconds": elapsed, "exit_code": status}
            )
            (directory / "timings.json").write_text(
                json.dumps(timings, indent=2), encoding="utf-8"
            )
            print(f"Check finished in {elapsed:.2f}s (exit {status}).", flush=True)
    print(
        "Quick checks passed. Full coverage, dependency audit and acceptance checks remain required."
        if args.quick
        else "Full quality gate passed.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
