"""Recorded evidence must not invent capabilities, versions or manual acceptance."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def policy_checker():
    spec = importlib.util.spec_from_file_location(
        "policy_checker", ROOT / "scripts/rclone_policy.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def policy():
    return json.loads((ROOT / "compatibility/rclone.json").read_text(encoding="utf-8"))


def write_policy(tmp_path, policy):
    path = tmp_path / "rclone.json"
    path.write_text(json.dumps(policy), encoding="utf-8")
    return path


def test_repository_evidence_and_phase_scope(policy_checker):
    recorded = policy_checker.load_policy(evidence_root=ROOT)
    assert recorded["minimum_api_version"] == "1.75.2"
    records = {item["version"]: item for item in recorded["tested_versions"]}
    assert records["1.75.1"]["capabilities_verified"] == ["executable_discovery"]
    assert "password_helper" in records["1.75.2"]["capabilities_verified"]
    assert "mounting" in recorded["capabilities_verified"]
    assert "mounting" not in recorded["capabilities_not_verified"]
    assert recorded["phase_acceptance"] == {
        "phase": 10,
        "status": "accepted",
        "date": "2026-11-04",
        "evidence": ["docs/PHASE_STATUS.md"],
    }


@pytest.mark.parametrize(
    "damage",
    [
        "stale_schema",
        "overlap",
        "missing_expectation",
        "unknown_capability",
        "unproven_baseline",
        "duplicate_version",
        "missing_mode",
        "legacy_version_acceptance",
        "bundled",
        "missing_date",
    ],
)
def test_contradictory_claims_are_rejected(policy_checker, policy, tmp_path, damage):
    record = policy["tested_versions"][1]
    if damage == "stale_schema":
        policy["schema_version"] = 1
    elif damage == "overlap":
        policy["capabilities_not_verified"].append("encryption")
    elif damage == "missing_expectation":
        del policy["capability_expectations"]["authenticated_rc"]
    elif damage == "unknown_capability":
        record["capabilities_verified"].append("bidirectional_sync")
    elif damage == "unproven_baseline":
        policy["minimum_api_version"] = "1.75.1"
    elif damage == "duplicate_version":
        policy["tested_versions"].append(copy.deepcopy(record))
    elif damage == "missing_mode":
        record["protection_modes"].remove("plaintext")
    elif damage == "legacy_version_acceptance":
        record["acceptance"] = "Accepted"
    elif damage == "bundled":
        policy["bundled_executable"] = True
    elif damage == "missing_date":
        del record["date"]
    with pytest.raises(ValueError):
        policy_checker.load_policy(write_policy(tmp_path, policy))


@pytest.mark.parametrize("scope", ["version", "phase"])
@pytest.mark.parametrize(
    "reference",
    [
        "docs/nonexistent-evidence.md",
        "../outside.md",
        "C:/outside.md",
        "docs\\evidence.md",
    ],
)
def test_missing_and_escaping_evidence_rejected(
    policy_checker, policy, tmp_path, reference, scope
):
    record = (
        policy["tested_versions"][1]
        if scope == "version"
        else policy["phase_acceptance"]
    )
    record["evidence"] = [reference]
    with pytest.raises(ValueError):
        policy_checker.load_policy(write_policy(tmp_path, policy), evidence_root=ROOT)


@pytest.mark.parametrize("status", ["pending", "accepted"])
@pytest.mark.parametrize("release_checks", [[], ["Fresh beta artifact checks"]])
def test_phase_decision_and_release_checklist_are_independent(
    policy_checker, policy, tmp_path, status, release_checks
):
    if status == "pending":
        policy["phase_acceptance"] = {"phase": 10, "status": status}
    policy["release_checks_pending"] = release_checks
    recorded = policy_checker.load_policy(
        write_policy(tmp_path, policy), evidence_root=ROOT
    )
    assert recorded["phase_acceptance"]["status"] == status
    assert recorded["release_checks_pending"] == release_checks
    assert "acceptance" not in recorded["tested_versions"][1]


@pytest.mark.parametrize(
    "acceptance",
    [
        None,
        {"phase": True, "status": "pending"},
        {"phase": 0, "status": "pending"},
        {"phase": 11, "status": "pending"},
        {"phase": 10, "status": "unknown"},
        {"phase": 10, "status": "accepted"},
        {
            "phase": 10,
            "status": "accepted",
            "date": 20261104,
            "evidence": ["docs/PHASE_STATUS.md"],
        },
        {
            "phase": 10,
            "status": "accepted",
            "date": "2026-02-30",
            "evidence": ["docs/PHASE_STATUS.md"],
        },
        {"phase": 10, "status": "accepted", "date": "2026-11-04", "evidence": []},
        {"phase": 10, "status": "pending", "date": "2026-11-04"},
    ],
)
def test_invalid_or_unsubstantiated_phase_decisions_rejected(
    policy_checker, policy, tmp_path, acceptance
):
    policy["phase_acceptance"] = acceptance
    with pytest.raises(ValueError):
        policy_checker.load_policy(write_policy(tmp_path, policy))


@pytest.mark.parametrize("checklist", [None, "pending", [""], ["check", "check"]])
def test_invalid_release_checklists_rejected(
    policy_checker, policy, tmp_path, checklist
):
    policy["release_checks_pending"] = checklist
    with pytest.raises(ValueError):
        policy_checker.load_policy(write_policy(tmp_path, policy))


def test_baseline_compares_numeric_versions_and_packaged_evidence_needs_no_checkout(
    policy_checker, policy, tmp_path
):
    record = policy["tested_versions"][1]
    record["version"] = "1.9.0"
    later = copy.deepcopy(record)
    later["version"] = "1.10.0"
    policy["tested_versions"].append(later)
    policy["minimum_api_version"] = "1.9.0"
    # The package preserves source references but the installed app has no source tree.
    assert (
        policy_checker.load_policy(write_policy(tmp_path, policy))[
            "minimum_api_version"
        ]
        == "1.9.0"
    )
