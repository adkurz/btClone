"""Reviewed parallel policy and pytest evidence for the local test runner.

Only these function-level integration workflows are independently isolated:
unique local directories, SQLite stores and credential namespaces, OS-assigned
RC/WebDAV ports, no GUI, OAuth callback, login registration or mounted volume.
New functions are serial until reviewed here. Never infer safety from a filename.
"""

import json
from collections import Counter
from pathlib import Path

import pytest

PARALLEL_TESTS = {
    "tests/test_remotes.py": (
        "test_real_crud_modes_sources",
        "test_preserve_secrets_and_block_dependent_mutations",
    ),
    "tests/test_configurations.py": (
        "test_direct_plaintext_rc_and_restart_no_keyring",
        "test_real_discovery_exact_override_and_no_password_command",
        "test_real_keyring_conversion_rotation_restore_and_private_create",
    ),
    "tests/test_preview_integration.py": (
        "test_real_preview_catalog_copy_sync_move_expiry_and_no_config_changes",
    ),
    "tests/test_preview_metadata_integration.py": (
        "test_real_timestamp_only_copy_and_sync_previews",
    ),
    "tests/test_scheduling_integration.py": (
        "test_real_daily_windows_time_and_restart",
        "test_real_scheduled_copy_overwrite_and_restart",
        "test_scheduled_move_and_sync_execute_automatically",
        "test_without_automation_no_files_change",
        "test_completed_preview_waits_for_modal_then_runs_without_review",
        "test_changed_profile_and_missing_source_pause",
        "test_automatic_sync_failure_pauses_without_retry",
        "test_current_protection_conversion_and_missing_credential_pause",
        "test_windows_logon_identity_stable_and_not_a_credential",
        "test_restart_after_reserved_preview_never_replays",
        "test_deleted_profile_removes_schedule_without_touching_files_or_history",
    ),
    "tests/test_schedule_atomicity_integration.py": (
        "test_failed_sync_storage_fault_and_restart_preserve_files_and_pause",
    ),
    "tests/test_schedule_clock_recovery_integration.py": (
        "test_real_clock_rollback_reenable_and_restart_resume_without_replay",
    ),
    "tests/test_transfer_review_release_integration.py": (
        "test_expired_manual_authority_allows_fresh_scheduled_transfer",
    ),
    "tests/test_transfers_integration.py": (
        "test_real_selected_rclone_defaults_match_public_metadata",
        "test_real_transfer_matrix",
        "test_real_sync_preview_limits_overwrites_backup_and_explicit_retry",
        "test_real_sync_unlimited_default_deletes_after_preview",
        "test_real_cancel_missing_credentials_and_review_invalidation",
        "test_real_webdav_crypt_and_network_failure",
    ),
}


def parallel_safe(nodeid: str, *, integration: bool, native: bool) -> bool:
    """Default to serial, including native tests in otherwise approved files."""
    path, _, function = nodeid.partition("::")
    return (
        integration
        and not native
        and function.split("[", 1)[0] in PARALLEL_TESTS.get(path, ())
    )


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--gate-plan", metavar="PATH")
    parser.addoption("--gate-results", metavar="PATH")


class Evidence:
    """The xdist controller receives all worker lifecycle reports."""

    def __init__(self) -> None:
        self.completed: Counter[str] = Counter()

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "teardown":
            self.completed[report.nodeid] += 1


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("--gate-results"):
        config.pluginmanager.register(Evidence(), "gate-evidence")


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    config = session.config
    if hasattr(config, "workerinput"):
        return
    plan = config.getoption("--gate-plan")
    if plan and exitstatus == 0:
        items = session.items
        data = {
            "all": [item.nodeid for item in items],
            "parallel": [
                item.nodeid
                for item in items
                if parallel_safe(
                    item.nodeid,
                    integration=item.get_closest_marker("integration") is not None,
                    native=item.get_closest_marker("native") is not None,
                )
            ],
        }
        Path(plan).write_text(json.dumps(data, indent=2), encoding="utf-8")
    results = config.getoption("--gate-results")
    if results:
        evidence = config.pluginmanager.get_plugin("gate-evidence")
        Path(results).write_text(
            json.dumps(dict(evidence.completed), indent=2), encoding="utf-8"
        )
