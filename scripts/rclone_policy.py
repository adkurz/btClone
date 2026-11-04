"""Validate recorded compatibility evidence, never grant runtime launch authority."""

import json
import re
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "compatibility/rclone.json"
PHASE4 = {
    "executable_discovery",
    "config_discovery",
    "config_management",
    "encryption",
    "authenticated_rc",
    "password_helper",
    "config_recovery",
    "provider_remote_workflows",
}
PHASE5 = PHASE4 | {
    "crypt_content_operations",
    "remote_dependency_graph",
    "oauth_candidate_workflows",
}
PHASE6 = PHASE5 | {"mounting"}
PHASE10 = PHASE6 | {
    "transfers",
    "scheduling",
    "vfs_diagnostics",
}


def unique_strings(value: Any, *, allow_empty: bool = False) -> set[str]:
    if (
        not isinstance(value, list)
        or (not value and not allow_empty)
        or any(not isinstance(item, str) or not item.strip() for item in value)
    ):
        raise ValueError("Compatibility policy requires nonempty string lists")
    if len(set(value)) != len(value):
        raise ValueError("Duplicate compatibility policy entries")
    return set(value)


def version_key(value: Any) -> tuple[int, ...]:
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Invalid recorded rclone version")
    return tuple(int(part) for part in value.split("."))


def validate_evidence(value: Any, evidence_root: Path | None) -> None:
    """Validate source references without treating file existence as test proof."""
    for reference in unique_strings(value):
        relative = PurePosixPath(reference)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or "\\" in reference
            or ":" in reference
        ):
            raise ValueError("Evidence must be a repository-relative path")
        if evidence_root is not None and not (evidence_root / reference).is_file():
            raise ValueError(f"Missing compatibility evidence: {reference}")


def validate_phase_acceptance(value: Any, evidence_root: Path | None) -> None:
    """Record a phase decision independently of version evidence and builds."""
    if (
        not isinstance(value, dict)
        or type(value.get("phase")) is not int
        or not 1 <= value["phase"] <= 10
        or value.get("status") not in ("pending", "accepted")
    ):
        raise ValueError("Invalid phase acceptance")
    fields = {"phase", "status"}
    if value["status"] == "accepted":
        fields |= {"date", "evidence"}
        if not isinstance(value.get("date"), str):
            raise ValueError("Accepted phase requires a decision date")
        date.fromisoformat(value["date"])
        validate_evidence(value.get("evidence"), evidence_root)
    if set(value) != fields:
        raise ValueError("Invalid phase acceptance fields")


def load_policy(
    path: Path = POLICY, *, evidence_root: Path | None = None
) -> dict[str, Any]:
    """Check scope, per-version evidence and the minimum *proven* full baseline.

    Source verification also requires repository-owned evidence paths to exist.
    A packaged snapshot retains these references without requiring source files
    on the user's machine. Neither mode probes or modifies user dependencies.
    """
    policy = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(policy, dict)
        or type(policy.get("schema_version")) is not int
        or policy.get("schema_version") != 3
    ):
        raise ValueError("Unsupported compatibility policy schema")
    verified = unique_strings(policy.get("capabilities_verified"))
    pending = unique_strings(policy.get("capabilities_not_verified"))
    if (
        verified not in (PHASE4, PHASE5, PHASE6, PHASE10)
        or verified & pending
        or "mounting" not in verified | pending
    ):
        raise ValueError("Contradictory recorded capability scope")
    expectations = policy.get("capability_expectations")
    if (
        not isinstance(expectations, dict)
        or set(expectations) != verified
        or any(
            not isinstance(value, str) or not value.strip()
            for value in expectations.values()
        )
    ):
        raise ValueError("Missing capability expectations")
    if policy.get("bundled_executable") is not False or policy.get(
        "required_probe"
    ) != {"command": ["version"], "platform": "windows", "architecture": "amd64"}:
        raise ValueError("Invalid external executable policy")
    for field in (
        "scope",
        "minimum_api_version_meaning",
        "runtime_policy",
        "hash_policy",
    ):
        if not isinstance(policy.get(field), str) or not policy[field].strip():
            raise ValueError("Missing compatibility policy explanation")
    validate_phase_acceptance(policy.get("phase_acceptance"), evidence_root)
    unique_strings(policy.get("release_checks_pending"), allow_empty=True)
    records = policy.get("tested_versions")
    if not isinstance(records, list) or not records:
        raise ValueError("Missing recorded version evidence")
    seen, proven, full = set(), set(), []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Invalid version evidence")
        version = record.get("version")
        key = version_key(version)
        if version in seen or (record.get("platform"), record.get("architecture")) != (
            "windows",
            "amd64",
        ):
            raise ValueError("Duplicate or unsupported recorded platform/version")
        seen.add(version)
        if not isinstance(record.get("date"), str):
            raise ValueError("Missing evidence date")
        date.fromisoformat(record["date"])
        capabilities = unique_strings(record.get("capabilities_verified"))
        if not capabilities <= verified:
            raise ValueError("Version claims an unverified capability")
        proven.update(capabilities)
        validate_evidence(record.get("evidence"), evidence_root)
        if "acceptance" in record:
            raise ValueError(
                "Version evidence cannot declare phase or build acceptance"
            )
        if capabilities == verified:
            if unique_strings(record.get("source_modes")) != {
                "rclone_default",
                "explicit_path",
                "managed_private",
            } or unique_strings(record.get("protection_modes")) != {
                "plaintext",
                "encrypted",
            }:
                raise ValueError("Incomplete source/protection evidence")
            full.append(key)
    if (
        proven != verified
        or not full
        or version_key(policy.get("minimum_api_version")) != min(full)
    ):
        raise ValueError("Minimum API baseline lacks complete recorded evidence")
    return policy


if __name__ == "__main__":
    policy = load_policy(evidence_root=ROOT)
    phase = policy["phase_acceptance"]
    print(
        f"Rclone policy: {len(policy['tested_versions'])} versions, "
        f"{len(policy['capabilities_verified'])} verified capability groups; "
        f"phase {phase['phase']}: {phase['status']}; "
        f"release checks pending: {len(policy['release_checks_pending'])}"
    )
