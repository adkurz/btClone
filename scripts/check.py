"""Run locked development checks or the full quality gate; stop on failure."""

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC_COMMANDS = (
    ("ruff", "check", "."),
    ("ruff", "format", "--check", "."),
    ("pyright",),
    ("python", "scripts/rclone_policy.py"),
    ("python", "scripts/translations.py", "check"),
    ("python", "scripts/translations.py", "compile"),
)
FULL_COMMANDS = (
    *STATIC_COMMANDS,
    (
        "pytest",
        "-q",
        "--cov",
        "--cov-report=term-missing",
        "--cov-report=xml",
        "--cov-report=json:target/coverage.json",
    ),
    ("python", "scripts/check_coverage.py"),
    ("bandit", "-r", "src", "-ll"),
    ("pip-audit", "--skip-editable"),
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
    args = parser.parse_args(argv)
    if args.tests and not args.quick:
        parser.error("--tests requires --quick; omit both for the full quality gate")

    commands = FULL_COMMANDS
    if args.quick:
        # --no-cov also overrides inherited pytest-cov options. Focused runs must
        # neither replace full-suite coverage evidence nor check an old report.
        focused = (("pytest", "-q", "--no-cov", *args.tests),) if args.tests else ()
        commands = (
            *STATIC_COMMANDS,
            ("pytest", "-q", "--no-cov", "-m", "not integration and not native"),
            *focused,
            ("bandit", "-r", "src", "-ll"),
        )
    print("Quick development checks" if args.quick else "Full quality gate", flush=True)
    for command in commands:
        invocation = ["uv", "run", "--locked", *command]
        print(subprocess.list2cmdline(invocation), flush=True)
        try:
            subprocess.run(invocation, cwd=ROOT, check=True)
        except subprocess.CalledProcessError as exc:
            print(f"Check failed (exit {exc.returncode}); stopping.", file=sys.stderr)
            return exc.returncode
    print(
        "Quick checks passed. Full coverage, dependency audit and acceptance checks remain required."
        if args.quick
        else "Full quality gate passed.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
