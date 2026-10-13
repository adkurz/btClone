"""Coverage thresholds must include unimported/new modules and exact counts."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "coverage_gate", Path(__file__).resolve().parents[1] / "scripts/check_coverage.py"
)
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def fixture_report(tmp_path, counts):
    files = {}
    for name, covered, total in counts:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# fixture source\n", encoding="utf-8")
        files[str(path)] = {
            "summary": {"covered_lines": covered, "num_statements": total}
        }
    return {"files": files}


def test_exact_thresholds_and_empty_initializers(tmp_path):
    report = fixture_report(
        tmp_path,
        [
            ("domain/models.py", 95, 100),
            ("__init__.py", 0, 0),
            ("ui/frame.py", 75, 100),
        ],
    )
    assert gate.validate(report, tmp_path) == []
    report["files"][str(tmp_path / "domain/models.py")]["summary"]["covered_lines"] = 94
    failures = gate.validate(report, tmp_path)
    assert len(failures) == 2
    assert "< 95%" in failures[0] and "< 85%" in failures[1]


def test_new_or_unimported_adapter_cannot_escape_gate(tmp_path):
    report = fixture_report(tmp_path, [("domain/models.py", 100, 100)])
    (tmp_path / "new_helper.py").write_text("raise RuntimeError\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete production inventory"):
        gate.validate(report, tmp_path)


@pytest.mark.parametrize(
    "covered,total", [(True, 1), (-1, 1), (2, 1), (1, -1), ("1", 1)]
)
def test_invalid_measurements_fail_closed(tmp_path, covered, total):
    report = fixture_report(tmp_path, [("password_helper.py", covered, total)])
    with pytest.raises(ValueError, match="Invalid coverage counts"):
        gate.validate(report, tmp_path)


def test_outside_source_and_empty_evidence_fail_closed(tmp_path):
    report = fixture_report(tmp_path, [("helper.py", 10, 10)])
    report["files"][str(tmp_path.parent / "foreign.py")] = {
        "summary": {"covered_lines": 10, "num_statements": 10}
    }
    with pytest.raises(ValueError, match="Unexpected"):
        gate.validate(report, tmp_path)
    with pytest.raises(ValueError, match="Incomplete"):
        gate.validate({"files": {}}, tmp_path)


def test_bad_report_is_a_failed_command(tmp_path, monkeypatch, capsys):
    report = tmp_path / "broken.json"
    report.write_text("invalid", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["check_coverage.py", "--report", str(report)])
    assert gate.main() == 1
    assert "rejected" in capsys.readouterr().out
