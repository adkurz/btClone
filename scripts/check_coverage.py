"""Enforce measured line coverage without hiding unimported production modules."""

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/rclone_manager"


def security_module(path: Path) -> bool:
    """Include domain, services, adapters and entry/helper dispatch boundaries.

    Native UI presentation has the overall threshold. Every other production
    module is included, so new adapters cannot silently escape the stricter gate.
    """
    return path.parts[0] != "ui"


def validate(report: dict[str, Any], source: Path = SOURCE) -> list[str]:
    """Return all unmet thresholds; absent measurements fail closed."""
    files = report["files"]
    failures = []
    measured = {}
    for name, entry in files.items():
        path = Path(name)
        if not path.is_absolute():
            path = ROOT / path
        path = path.resolve()
        if path in measured or not path.is_relative_to(source.resolve()):
            raise ValueError("Unexpected or duplicate measured source")
        summary = entry["summary"]
        covered, total = summary["covered_lines"], summary["num_statements"]
        if (
            type(covered) is not int
            or type(total) is not int
            or not 0 <= covered <= total
        ):
            raise ValueError("Invalid coverage counts")
        measured[path] = (covered, total)
    expected = set(source.resolve().rglob("*.py"))
    if not expected or set(measured) != expected:
        missing = sorted(
            str(path.relative_to(source)) for path in expected - measured.keys()
        )
        raise ValueError(f"Incomplete production inventory: {missing}")
    covered_all = total_all = 0
    for path, (covered, total) in sorted(measured.items()):
        covered_all += covered
        total_all += total
        relative = path.relative_to(source)
        if security_module(relative) and covered * 100 < total * 95:
            failures.append(
                f"{relative.as_posix()}: {covered}/{total} ({covered / total:.2%}) < 95%"
            )
    if not total_all:
        raise ValueError("Empty coverage report")
    if covered_all * 100 < total_all * 85:
        failures.append(
            f"Overall: {covered_all}/{total_all} ({covered_all / total_all:.2%}) < 85%"
        )
    print(
        f"Overall measured coverage: {covered_all}/{total_all} ({covered_all / total_all:.2%})"
    )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "target/coverage.json")
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        failures = validate(report)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"Coverage evidence rejected: {exc}")
        return 1
    for failure in failures:
        print(failure)
    if not failures:
        print("Every security/domain module meets 95%; overall coverage meets 85%.")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
