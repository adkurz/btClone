"""Timing hints may change ordering, never inventory or acceptance."""

import json
import os

import pytest
from test_test_runner import load_script

timing = load_script("test_timing")
longest_first = timing.longest_first
read_durations = timing.read_durations
recent_durations = timing.recent_durations


def write_report(root, *, seconds="12.5"):
    root.mkdir(parents=True, exist_ok=True)
    (root / "complete.json").write_text(json.dumps({"tests": 1, "parallel": 1}))
    (root / "parallel.xml").write_text(
        f'<testsuites><testsuite><testcase classname="tests.test_remotes" '
        f'name="test_case[encrypted]" time="{seconds}"/></testsuite></testsuites>',
        encoding="utf-8",
    )


def test_timings_include_setup_and_teardown_and_only_reorder_collected_nodes(tmp_path):
    write_report(tmp_path)
    hints = read_durations(tmp_path)
    slow = "tests/test_remotes.py::test_case[encrypted]"
    fast, new = "tests/test_other.py::test_fast", "tests/test_new.py::test_new"
    assert hints == {slow: 12.5}
    hints[fast] = 0.1
    hints["tests/test_deleted.py::test_gone"] = 100
    nodes = [fast, slow, new]
    assert longest_first(nodes, hints) == [new, slow, fast]
    assert nodes == [fast, slow, new]


@pytest.mark.parametrize("seconds", ["nan", "inf", "-1", "86401", "oops"])
def test_invalid_timing_hints_are_ignored(tmp_path, seconds):
    write_report(tmp_path, seconds=seconds)
    assert read_durations(tmp_path) == {}


def test_corrupt_oversized_and_missing_reports_are_optional(tmp_path, monkeypatch):
    assert read_durations(tmp_path) == {}
    write_report(tmp_path)
    monkeypatch.setattr(timing, "MAX_REPORT_BYTES", 1)
    assert read_durations(tmp_path) == {}
    monkeypatch.setattr(timing, "MAX_REPORT_BYTES", 10000)
    (tmp_path / "parallel.xml").write_text("truncated <xml")
    assert read_durations(tmp_path) == {}


def test_full_run_hints_take_precedence_and_incomplete_runs_are_ignored(tmp_path):
    full = tmp_path / "target/checks/old/full"
    write_report(full)
    write_report(tmp_path / "target/test-runs/new", seconds="2")
    incomplete = tmp_path / "target/checks/new/full"
    write_report(incomplete, seconds="99")
    (incomplete / "complete.json").unlink()
    assert recent_durations(tmp_path) == read_durations(full)
    (full / "complete.json").write_text("broken")
    assert list(recent_durations(tmp_path).values()) == [2.0]


def test_corrupt_recent_run_does_not_hide_older_full_timings(tmp_path):
    older = tmp_path / "target/checks/old/full"
    newer = tmp_path / "target/checks/new/full"
    write_report(older)
    write_report(newer)
    (newer / "complete.json").write_text("incomplete json {")
    os.utime(older / "complete.json", (100, 100))
    os.utime(newer / "complete.json", (200, 200))
    assert recent_durations(tmp_path) == read_durations(older)
