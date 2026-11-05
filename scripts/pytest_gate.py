"""Reviewed parallel policy and pytest evidence for the local test runner.

Only these function-level integration workflows are independently isolated:
unique local directories, SQLite stores and credential namespaces, OS-assigned
RC/protocol ports, no GUI, OAuth callback or login registration. Reviewed mounts
use unique directory targets and private caches, never automatic drive letters.
New functions are serial until reviewed here. Never infer safety from a filename.
"""

import json
from collections import Counter
from pathlib import Path

import pytest

PARALLEL_TESTS = {
    "tests/test_bisync_integration.py": (
        "test_real_initialization_two_way_updates_deletions_and_restart",
        "test_real_conflicts_default_keeps_both_and_explicit_resync_preference",
        "test_real_deletion_guard_force_and_changed_filters_never_auto_resync",
        "test_real_backups_on_both_sides_and_overlap_rejection",
        "test_real_scheduled_bisync_requires_initialization_then_propagates_both_ways",
        "test_real_baseline_replacement_revokes_review_without_writing",
        "test_real_cancelled_bisync_keeps_state_and_requires_explicit_recovery",
        "test_local_alias_repointing_never_reuses_the_old_baseline",
    ),
    "tests/test_bisync_recovery.py": (
        "test_recover_preview_preserves_backups_and_runs_without_resync",
        "test_recovery_preview_requires_valid_opted_in_backup_pair",
    ),
    "tests/test_bisync_access_integration.py": (
        "test_real_access_initialization_requires_matching_unfiltered_markers",
    ),
    "tests/test_bisync_preview_integration.py": (
        "test_real_bisync_report_shows_new_changed_deleted_and_long_paths",
    ),
    "tests/test_bisync_check_only.py": (
        "test_check_only_preview_preserves_valid_missing_and_mismatched_state",
    ),
    "tests/test_transfer_configuration_integration.py": (
        "test_real_config_updates_before_confirmed_start",
    ),
    "tests/test_transfer_config_target.py": (
        "test_linked_configuration_target_blocks_save_preview_and_execution",
    ),
    "tests/test_transfer_links_integration.py": (
        "test_junctions_block_save_existing_preview_and_late_execution",
        "test_local_backend_link_options_and_final_launch_check",
    ),
    "tests/test_transfer_namespace_integration.py": (
        "test_wrapped_namespace_blocks_save_existing_preview_and_changed_review",
    ),
    "tests/test_transfer_overlap_integration.py": (
        "test_real_overlapping_webdav_roots_block_save_preview_and_execution",
    ),
    "tests/test_transfer_latest_integration.py": (
        "test_real_results_remain_available_after_paging_upgrade_and_restart",
    ),
    "tests/test_transfer_eta_integration.py": (
        "test_real_transfer_reports_positive_eta_before_completion",
    ),
    "tests/test_workload_guards_integration.py": (
        "test_source_changes_and_referenced_remote_deletion_are_guarded",
    ),
    "tests/test_schedule_authority_integration.py": (
        "test_nested_retarget_pauses_all_source_and_protection_modes",
        "test_changed_targets_never_bootstrap_or_reuse_preview_authority",
        "test_verified_renewals_survive_restart_but_new_grants_require_reapproval",
        "test_source_and_backup_alias_changes_also_revoke_authority",
    ),
    "tests/test_crypt_remotes_integration.py": (
        "test_crypt_nested_graph_modes_sources",
        "test_crypt_over_real_writable_webdav",
    ),
    "tests/test_remote_connections.py": (
        "test_real_empty_bad_credentials_and_host_trust",
        "test_real_untrusted_https_certificate_is_rejected",
    ),
    "tests/test_remote_test_trust.py": (
        "test_unknown_wrappers_and_nested_untrusted_sftp_never_contact_backend",
        "test_verified_nested_sftp_survives_unrelated_unknown_wrapper",
        "test_nested_external_ssh_command_is_rejected_before_listing",
    ),
    "tests/test_crypt_boolean_safety.py": (
        "test_imported_crypt_options_remain_usable_and_changes_require_consent",
        "test_invalid_imported_crypt_values_reach_rclone_and_return_redacted_failure",
    ),
    # Each mount below has a UUID workspace/directory target, an isolated cache,
    # an authenticated ephemeral RC port, and finally cleanup of owned processes.
    # Mixed directory/automatic-drive matrices deliberately remain serial.
    "tests/test_mount_restart.py": ("test_real_directory_mount_manager_restart",),
    "tests/test_mount_recovery_identity.py": (
        "test_retained_writes_refuse_renamed_and_changed_chain_then_resume",
        "test_real_in_place_rclone_update_resumes_retained_writes",
    ),
    "tests/test_mount_recovery_integration.py": (
        "test_owned_crash_automatic_recovery_uploads_exact_payload",
        "test_saved_recovery_after_manager_restart_requires_review_before_replay",
        "test_protection_change_blocks_open_writes_then_rebuilds_launch",
    ),
    "tests/test_mount_readiness.py": (
        "test_real_pending_write_survives_readiness_exhaustion_and_manual_health_reset",
    ),
    "tests/test_mount_configuration_refresh.py": (
        "test_real_token_refresh_preserves_mount_writes_and_authority",
        "test_new_mount_refreshes_stale_binding_once_without_touching_file",
        "test_in_place_reversion_recovers_ready_view_without_regranting_authority",
    ),
    "tests/test_vfs_maintenance_integration.py": (
        "test_real_queue_cache_capability_and_metadata_safety",
    ),
    "tests/test_mount_outages_integration.py": (
        "test_live_backend_outage_never_restarts_or_discards_writes",
    ),
    "tests/test_mounts.py": (
        "test_real_directory_mount_round_trip",
        "test_webdav_and_crypt_mount_content",
        "test_independent_mounts_pending_stop_and_force_recovery",
        "test_actual_vfs_modes_and_readonly_enforcement",
        "test_real_failed_mount_start_retains_uncertain_launch",
    ),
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
    "tests/test_move_identical_integration.py": (
        "test_real_move_identical_files_review_then_remove_sources",
        "test_real_move_failed_source_deletion_is_not_normalized",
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
