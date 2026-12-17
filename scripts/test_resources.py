"""Reviewed tests that can run independently across local pytest workers."""

PARALLEL_NATIVE_TESTS = {
    "tests/test_backend_metadata.py": (
        "test_real_spaced_provider_metadata_reaches_native_views_unchanged",
        "test_native_remotes_do_not_disclose_invalid_backend_or_option_values",
    ),
    "tests/test_remote_edit_values.py": (
        "test_webdav_headers_use_protected_native_editing",
        "test_unfamiliar_sensitive_field_uses_native_metadata",
        "test_real_native_editor_values_and_changed_only_save",
    ),
    "tests/test_remote_settings_native.py": (
        "test_settings_show_applicable_page_controls",
        "test_real_dropbox_metadata_reaches_settings_checkbox",
    ),
    "tests/test_password_edit_roundtrip.py": (
        "test_password_edits_save_exact_values_and_cancel_preserves_config",
    ),
    "tests/test_remote_setup_delivery_native.py": (
        "test_setup_admission_failure_preserves_config_and_allows_explicit_cancel",
    ),
    "tests/test_native_choices.py": (
        "test_suggestions_preserve_defaults_and_saved_values",
        "test_numeric_off_suggestion_preserves_saved_values",
        "test_numeric_off_edit_round_trips_through_real_rclone",
        "test_custom_values_use_inline_validation",
        "test_secret_examples_remain_password_fields",
        "test_file_picker_preserves_text_with_or_without_suggestions",
        "test_actual_rclone_suggestions_allow_inline_custom_values",
    ),
}

PARALLEL_TESTS = {
    "tests/test_config_safety.py": (
        "test_disk_full_at_write_retains_original_and_journal",
        "test_missing_active_file_never_recreated",
        "test_backup_metadata_cannot_authorize_deleting_an_external_file",
        "test_retained_backup_generation_cannot_be_retired_before_last_backup",
    ),
    "tests/test_remote_graph_recovery.py": (
        "test_live_wrapper_edits_keep_connection_guard_for_cycles_and_missing_targets",
        "test_nested_trust_and_inline_secrets_are_not_exposed",
        "test_wrapper_readback_uses_rclones_written_target",
    ),
    "tests/test_config_rc_validation.py": (
        "test_malformed_reply_cannot_replace_binding_or_expose_fields",
        "test_rc_error_limits_and_cancellation_remain_safe_codes",
    ),
    "tests/test_config_retention.py": (
        "test_real_same_mode_rotation_restore_and_restart",
    ),
    "tests/test_config_size_limits.py": (
        "test_real_large_rc_config_round_trip_and_restart",
    ),
    "tests/test_remote_registry_cache.py": (
        "test_real_schema_cache_keeps_source_revisions_and_credentials_authoritative",
    ),
    "tests/test_temporary_transfers_integration.py": (
        "test_temporary_bisync_is_rejected_before_preview",
    ),
    "tests/test_transfer_mount_caches.py": (
        "test_existing_transfer_and_review_protect_custom_cache",
    ),
    "tests/test_remote_password_steps.py": (
        "test_all_step_password_is_obscured_over_rc_and_authenticates",
        "test_failed_password_encoding_preserves_the_partial_definition",
    ),
    "tests/test_password_helper_isolation.py": (
        "test_source_helper_rejects_unregistered_reference_without_importing_cwd",
        "test_source_helper_ignores_python_import_environment",
        "test_real_rclone_helper_ignores_shadow_package_and_preserves_modes",
    ),
    "tests/test_remote_safety.py": (
        "test_real_continuation_cancel_and_timeout",
        "test_real_continuation_completes_live_setup",
        "test_stale_remote_inputs_and_rename_after_failed_readback",
    ),
    "tests/test_config_helpers.py": (
        "test_no_gui_probe_reports_real_readiness_and_sanitized_failure",
    ),
    "tests/test_config_rc_client.py": (
        "test_real_controller_owns_one_client_and_releases_it",
    ),
    "tests/test_config_journal_upgrade.py": (
        "test_old_journal_is_ignored_and_existing_profiles_are_preserved",
    ),
    "tests/test_remote_repository.py": (
        "test_real_v1_migration_preserves_bindings_backups_and_new_ids",
    ),
    "tests/test_remote_setup_cancel.py": (
        "test_cancel_after_completed_rclone_step_reports_written_remote",
        "test_cancel_before_next_non_oauth_provider_question",
    ),
    "tests/test_config_recovery.py": (
        "test_restore_checks_the_backed_up_revision",
        "test_conflicting_external_writer_never_overwritten",
        "test_invalid_live_config_requires_an_explicit_restore",
        "test_cancellation_and_failed_store_preserve_plaintext",
        "test_live_password_change_can_register_password_after_metadata_failure",
        "test_protection_change_rejects_external_write_after_backup",
        "test_failed_live_encryption_removal_keeps_file_and_credential",
        "test_live_encryption_removal_recovers_on_reload_without_journal",
        "test_protection_command_without_effect_keeps_file_and_binding",
        "test_held_handle_blocks_native_writes_and_readonly_reload",
        "test_corruption_cannot_become_ready_plaintext",
        "test_failed_first_creation_leaves_no_file_or_active_binding",
    ),
    "tests/test_config_boundaries.py": (
        "test_unavailable_binary_and_unverified_help_never_enable_protection",
        "test_changed_executable_and_locked_source_are_rejected_before_launch",
        "test_stale_preview_and_cancelled_acceptance_preserve_binding",
        "test_empty_validation_result_cannot_replace_active_binding",
        "test_reload_changed_source_retains_previous_identity",
        "test_operation_refuses_missing_binding_changed_context_and_default",
        "test_candidate_validation_failure_never_writes_live_file",
        "test_commit_guards_and_failed_readback_keep_active_binding",
        "test_backup_bounds_preserve_state",
        "test_non_encrypted_backup_cannot_register_password",
    ),
    "tests/test_config_cleanup.py": (
        "test_real_saved_result_survives_cleanup_across_sources_and_modes",
        "test_failed_copy_keeps_a_reviewable_work_file",
        "test_created_config_survives_seed_cleanup_failure",
    ),
    "tests/test_config_discovery.py": (
        "test_discovery_against_same_context_rclone_oracle",
        "test_changed_defaults_picker_precedence_and_same_name_isolation",
        "test_approved_location_context_is_frozen_and_requires_reacceptance",
    ),
    "tests/test_config_overview.py": (
        "test_one_read_overview_and_saved_result_keep_live_authority",
        "test_overview_handles_live_edits_and_identity_store_failure",
        "test_live_operation_checks_source_context_and_cancellation",
    ),
    "tests/test_config_credentials.py": (
        "test_actual_credential_persistence_deleted_wrong_password_and_rebind",
        "test_actual_authenticated_rc_json_read_write",
        "test_cold_plaintext_restart_never_imports_keyring",
        "test_helper_rejects_unregistered_reference_and_plaintext_without_output",
    ),
    "tests/test_remote_faults.py": (
        "test_setup_responses_fail_closed",
        "test_onedrive_drive_rejection_leaves_partial_remote",
        "test_removed_secret_empty_input_and_snapshot_faults",
        "test_connection_failures_cleanup",
    ),
    "tests/test_remote_review_regressions.py": (
        "test_actual_scalar_defaults_and_case_distinct_names",
        "test_connection_uses_external_edit_without_reloading",
        "test_large_legacy_work_inventory_allows_live_setup_test_and_rewrite",
        "test_readback_keeps_unset_written_before_a_failed_update",
        "test_unknown_backend_diagnostics_are_redacted",
        "test_sensitive_identifiers_populate_editor_but_key_bodies_stay_private",
        "test_legacy_credential_urls_are_hidden_and_can_be_corrected",
        "test_create_catalog_cannot_cross_configurations",
    ),
    "tests/test_remote_host_trust.py": (
        "test_permanent_trust_and_rotation_preserve_source_and_secrets",
        "test_trust_refuses_expired_offer_changed_host_or_missing_credential",
        "test_failed_live_host_key_save_preserves_existing_trust",
    ),
    "tests/test_config_copy.py": (
        "test_private_import_export_preserves_all_fields_and_original",
        "test_plaintext_create_copy_save_restore_with_unavailable_store",
        "test_private_copy_defers_config_directory_references",
        "test_restore_with_explicit_target_mode_and_backup_password_recovery",
        "test_encrypted_private_import_can_use_a_different_password",
    ),
    "tests/test_config_work_integration.py": (
        "test_live_other_process_is_protected_and_crash_receipt_survives_restart",
        "test_completed_real_configuration_operations_leave_no_work_files",
    ),
    "tests/test_bisync_webdav_integration.py": (
        "test_webdav_url_change_reaches_rclone_bisync",
    ),
    "tests/test_remote_oauth_token_copy.py": (
        "test_oauth_duplicate_rename_keeps_exact_stored_credentials",
    ),
    "tests/test_bisync_integration.py": (
        "test_real_initialization_two_way_updates_deletions_and_restart",
        "test_real_conflicts_default_keeps_both_and_explicit_resync_preference",
        "test_real_deletion_guard_force_and_changed_filters_never_auto_resync",
        "test_real_backups_on_both_sides",
        "test_real_scheduled_bisync_requires_initialization_then_propagates_both_ways",
        "test_rclone_reports_invalid_baseline_after_preview",
        "test_real_cancelled_bisync_keeps_state_and_requires_explicit_recovery",
        "test_local_alias_repointing_never_reuses_the_old_baseline",
        "test_real_mixed_bisync_filters_keep_old_baseline_and_require_resync",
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
        "test_real_bisync_report_flags_dry_run_directory_removals_and_file_conflicts",
    ),
    "tests/test_bisync_check_only.py": (
        "test_check_only_preview_preserves_valid_missing_and_mismatched_state",
    ),
    "tests/test_transfer_configuration_integration.py": (
        "test_real_config_updates_before_confirmed_start",
    ),
    "tests/test_transfer_config_target.py": (
        "test_copy_includes_linked_configuration_and_follows_live_binding",
    ),
    "tests/test_transfer_links_integration.py": (
        "test_copy_uses_rclone_junction_handling",
    ),
    "tests/test_transfer_namespace_integration.py": (
        "test_wrapped_mount_cache_rechecked_at_save_preview_and_run",
        "test_encoded_local_path_cannot_redirect_to_a_mount_cache",
        "test_inline_local_alias_rechecks_the_mount_cache_for_saved_transfers",
        "test_wrapped_namespace_blocks_save_existing_preview_and_changed_review",
    ),
    "tests/test_transfer_overlap_integration.py": (
        "test_real_webdav_roots_are_passed_to_rclone",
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
    "tests/test_live_rclone_config_integration.py": (
        "test_startup_and_mutations_use_the_live_file",
        "test_remote_mutations_preserve_name_added_after_catalog_read",
        "test_edit_surfaces_rclone_save_failure",
        "test_enabled_schedule_uses_changed_remote_after_restart",
        "test_copy_rename_and_delete_use_rclone_sections",
        "test_bisync_runs_directly_with_retained_listings",
    ),
    "tests/test_crypt_remotes_integration.py": (
        "test_crypt_nested_graph_modes_sources",
        "test_crypt_over_real_writable_webdav",
    ),
    "tests/test_remote_connections.py": (
        "test_real_empty_bad_credentials_and_host_trust",
        "test_real_untrusted_https_certificate_is_rejected",
        "test_webdav_reports_provider_status_without_exposing_response",
    ),
    "tests/test_remote_test_trust.py": (
        "test_sftp_rclone_policy_and_unknown_wrapper_boundaries",
        "test_sftp_live_probe_reports_save_failure_and_preserves_old_artifacts",
        "test_verified_nested_sftp_survives_unrelated_unknown_wrapper",
        "test_connection_uses_configured_ssh_client",
    ),
    "tests/test_crypt_boolean_safety.py": (
        "test_imported_crypt_options_remain_usable_after_live_changes",
        "test_invalid_imported_crypt_values_reach_rclone_and_return_redacted_failure",
        "test_backend_changes_to_crypt_options_are_read_back_in_place",
        "test_real_crypt_continuation_applies_submitted_options",
        "test_rclone_effective_boolean_spellings_against_real_crypt_content",
    ),
    # Only explicit directory-target workflows are independent of shared drive
    # letters. Recovery/VFS/config-refresh workflows use real automatic drives
    # (also under RedirectionGuard) and must stay serial.
    "tests/test_mount_restart.py": ("test_real_directory_mount_manager_restart",),
    "tests/test_mounts.py": ("test_real_directory_mount_round_trip",),
    "tests/test_remotes.py": (
        "test_real_crud_modes_sources",
        "test_preserve_secrets_and_delete_only_the_selected_definition",
    ),
    "tests/test_configurations.py": (
        "test_direct_plaintext_rc_and_restart_no_keyring",
        "test_real_discovery_exact_override_and_no_password_command",
        "test_real_keyring_conversion_rotation_restore_and_private_create",
    ),
    "tests/test_preview_integration.py": (
        "test_real_preview_catalog_copy_sync_move_and_older_review",
    ),
    "tests/test_preview_metadata_integration.py": (
        "test_real_timestamp_only_copy_and_sync_previews",
    ),
    "tests/test_scheduling_integration.py": (
        "test_real_daily_windows_time_and_restart",
        "test_real_scheduled_copy_overwrite_and_restart",
        "test_scheduled_move_and_sync_execute_automatically",
        "test_legacy_preview_schedule_does_not_change_files",
        "test_automatic_dispatch_waits_until_ui_allows_new_work",
        "test_profile_edit_pauses_schedule_until_reenabled",
        "test_profile_edit_fails_if_schedule_pause_cannot_be_saved",
        "test_schedule_reactivation_after_reselecting_same_file",
        "test_pauses_for_missing_source",
        "test_automatic_sync_failure_pauses_without_retry",
        "test_current_protection_conversion_and_missing_credential_pause",
        "test_login_sync_waits_until_next_sign_in",
        "test_windows_logon_identity_stable_and_not_a_credential",
        "test_restart_before_recording_completion_never_replays",
        "test_deleted_profile_removes_schedule_without_touching_files_or_history",
    ),
    "tests/test_schedule_atomicity_integration.py": (
        "test_failed_sync_storage_fault_and_restart_preserve_files_and_pause",
    ),
    "tests/test_schedule_clock_recovery_integration.py": (
        "test_real_clock_rollback_reenable_and_restart_resume_without_replay",
    ),
    "tests/test_transfer_review_release_integration.py": (
        "test_automatic_run_supersedes_completed_manual_preview",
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
    """Allow only explicitly reviewed cases, including process-local wx controls."""
    path, _, function = nodeid.partition("::")
    function = function.split("[", 1)[0]
    if native:
        return function in PARALLEL_NATIVE_TESTS.get(path, ())
    return integration and function in PARALLEL_TESTS.get(path, ())
