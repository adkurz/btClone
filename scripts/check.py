"""The manually invoked local locked quality gate. Stop at the first failure."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = (
    ("ruff", "check", "."),
    ("ruff", "format", "--check", "."),
    ("pyright",),
    ("python", "scripts/rclone_policy.py"),
    ("python", "scripts/translations.py", "check"),
    ("python", "scripts/translations.py", "compile"),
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


def main() -> int:
    for command in COMMANDS:
        print("uv run --locked " + " ".join(command), flush=True)
        subprocess.run(["uv", "run", "--locked", *command], cwd=ROOT, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
