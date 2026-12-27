"""Reviewed Windows resource requirements for grouped pytest workers."""

# The checked-in policy owns resource assignments for every parameter case.
DESKTOP = "desktop"
DRIVES = "drives"
OAUTH = "oauth"
OAUTH_WITH_DRIVES = "oauth-with-drives"
DESKTOP_WITH_DRIVES = "desktop-with-drives"
COMBINED_DRIVE_GROUPS = {OAUTH_WITH_DRIVES: OAUTH, DESKTOP_WITH_DRIVES: DESKTOP}
WINDOWS_RESOURCES = {DESKTOP, DRIVES, OAUTH, *COMBINED_DRIVE_GROUPS}

# Native tests with additional resources keep that ownership through teardown.
# Desktop cases with a live drive also require their group's private drive pool.
OWNED_WINDOW_TESTS = {
    DRIVES: {
        "tests/test_mount_native.py": ("test_remove_crypt_while_its_base_is_mounted",),
        "tests/test_mount_restart_native.py": (
            "test_native_saved_profile_startup_and_interrupted_resume",
        ),
        "tests/test_transfer_mounts_native.py": (
            "test_direct_and_reviewed_transfers_keep_the_live_mount",
        ),
        "tests/test_background_polling_native.py": (
            "test_force_stop_terminates_owned_mount_while_status_worker_is_blocked",
            "test_slow_mount_checks_allow_transfer_completion_and_cancel",
        ),
        "tests/test_mount_workload_native.py": (
            "test_pending_exit_and_stale_actions_preserve_real_queued_writes",
        ),
        "tests/test_session_shutdown_native.py": (
            "test_windows_query_unmounts_idle_writable_drive_without_cache",
            "test_windows_query_retains_only_pending_writes",
        ),
    },
    DESKTOP_WITH_DRIVES: {
        "tests/test_mount_activity_native.py": (
            "test_background_faults_persist_once_without_recovery_loss",
        ),
        "tests/test_mount_start_failure_native.py": (
            "test_exceptional_start_refreshes_rows_and_releases_cancel",
        ),
        "tests/test_mount_native.py": ("test_native_mount_profile_worker_and_exit",),
    },
    OAUTH: {
        "tests/test_remote_setup_native.py": (
            "test_inline_oauth_real_source_protection_matrix",
            "test_inline_oauth_original_preserved_and_selectable_failure",
        ),
        "tests/test_remote_reauthorization_native.py": (
            "test_reauthorization_shared_source_protection_flow",
            "test_reauthorization_cancel_keeps_changes_written_before_sign_in",
        ),
        "tests/test_remote_question_defaults_native.py": (
            "test_form_answers_continue_through_oauth_and_save_on_completion",
        ),
    },
}

# These already-reviewed drive cases use only the current pytest process to
# select drives. Their assertions require real mounts and retained target
# identity, and work with distinct, sufficiently large candidate pools.
DRIVE_POOL_MODULES = {
    "tests/test_login_mounts.py",
    "tests/test_mount_configuration_refresh.py",
    "tests/test_mount_outages_integration.py",
    "tests/test_mount_readiness.py",
    "tests/test_mount_recovery_identity.py",
    "tests/test_mount_recovery_integration.py",
    "tests/test_vfs_maintenance_integration.py",
}
DRIVE_POOL_FUNCTIONS = {
    "tests/test_remote_path_limits.py": {"test_mount_long_remote_path_and_verify_vfs"},
    "tests/test_mounts.py": {
        "test_real_pooled_automatic_drive_round_trip",
        "test_webdav_and_crypt_mount_content",
        "test_independent_mounts_pending_stop_and_retained_removal",
        "test_independent_remote_changes_and_config_copies_with_live_mount",
        "test_remote_removal_leaves_running_mount_after_external_edit",
        "test_actual_vfs_modes_and_readonly_enforcement",
        "test_real_failed_mount_start_retains_uncertain_launch",
    },
    "tests/test_live_rclone_config_integration.py": {
        "test_next_mount_uses_externally_changed_alias",
    },
    "tests/test_scheduling_integration.py": {
        "test_scheduled_transfer_runs_with_independent_mount",
    },
}
DRIVES_PER_POOL = 2


def pool_compatible(nodeid: str) -> bool:
    """Check that the function was reviewed both for drives and for pool use."""
    path, _, function = nodeid.partition("::")
    name = function.split("[", 1)[0]
    return (
        name in DRIVE_POOL_FUNCTIONS.get(path, ())
        or name in OWNED_WINDOW_TESTS[DRIVES].get(path, ())
        or (path in DRIVE_POOL_MODULES and name in RESOURCE_TESTS[DRIVES].get(path, ()))
    )


RESOURCE_TESTS = {
    DESKTOP: {
        "tests/test_crypt_consent_native.py": (
            "test_crypt_settings_show_risks_and_save_real_options",
        ),
        "tests/test_remote_native.py": ("test_native_real_remote_workflows",),
        "tests/test_transfer_review_release_native.py": (
            "test_cancelled_native_review_allows_another_scheduled_profile",
        ),
        "tests/test_preview_native.py": (
            "test_real_review_list_search_details_and_older_preview_choices",
        ),
        "tests/test_transfer_preview_native.py": (
            "test_cancel_during_preview_preparation_never_opens_review_or_launches",
        ),
        "tests/test_scheduling_native.py": (
            "test_real_native_worker_schedule_copy_and_visible_status",
        ),
        "tests/test_bisync_native.py": (
            "test_native_real_bisync_resync_start_and_cancel",
        ),
        "tests/test_dependency_rescan_native.py": (
            "test_check_again_finds_relocated_rclone_without_switching",
        ),
        "tests/test_mount_empty_config_native.py": (
            "test_mount_creation_before_and_after_first_remote",
        ),
        "tests/test_config_native.py": (
            "test_configuration_escape_closes_dialog",
            "test_configuration_entry_opens_installations_without_selected_rclone",
            "test_native_source_create_export_protection_and_recovery_actions",
            "test_startup_opens_configuration_only_without_an_active_binding",
            "test_native_configuration_worker_labels_and_localization",
        ),
        "tests/test_config_cleanup_native.py": (
            "test_native_cleanup_warning_preserves_saved_state",
        ),
        "tests/test_config_work_native.py": (
            "test_work_files_native_review_preserves_active",
        ),
        "tests/test_config_password_native.py": (
            "test_invalid_new_password_can_be_corrected_or_cancelled",
            "test_existing_password_empty_validation_allows_correction",
            "test_generated_password_is_shown_once_then_masked",
            "test_keyboard_validation_then_enter_or_escape",
        ),
        "tests/test_remote_host_trust_native.py": (
            "test_native_permanent_trust_requires_consent_and_preserves_cancelled_config",
        ),
        "tests/test_remote_dialog_keyboard_native.py": (
            "test_ctrl_n_opens_and_escape_cancels_remote_setup",
        ),
        "tests/test_transfer_completion_native.py": (
            "test_real_preview_reads_current_config_after_external_write",
        ),
        "tests/test_transfer_save_native.py": (
            "test_native_edit_shortcut_targets_focused_profile_list",
            "test_native_transfer_save_failure_correction_and_cancel",
            "test_native_remote_slash_paths_save_without_backup",
            "test_native_saved_profile_closes_despite_postcommit_fault",
        ),
        "tests/test_transfer_restart_native.py": (
            "test_restart_loads_external_config_edit_and_can_create_and_preview",
            "test_unresolved_transfer_prerequisite_offers_recovery_without_switching_source",
        ),
        "tests/test_remote_selection_native.py": (
            "test_remote_selection_recovery_restores_only_a_matching_identity",
        ),
        "tests/test_config_location_native.py": (
            "test_active_location_all_sources_and_protection_modes",
            "test_candidates_cancelled_and_failed_selection_preserve_active_location",
            "test_legacy_adoption_requires_consent_before_claiming_an_active_source",
            "test_clipboard_failures_close_owned_clipboard",
            "test_open_folder_failure_is_reviewable_without_changing_source",
        ),
        "tests/test_connection_results_native.py": (
            "test_original_rclone_error_wraps_with_the_dialog_width",
            "test_result_dialog_and_column",
        ),
        "tests/test_remote_assistant.py": (
            "test_connection_type_picker_selection",
            "test_change_type_preserves_name_and_discards_provider_inputs",
            "test_assistant_navigation_review_and_validation",
            "test_edit_keeps_redacted_values_and_only_submits_changes",
            "test_advanced_invalid_value_and_cancel",
            "test_native_advanced_checkbox_visibility_and_retained_input",
            "test_provider_questions_can_defer_required_input",
            "test_field_details_removal_is_explicit_and_cancel_preserves_it",
            "test_boolean_checkbox_uses_default_or_saved_value",
            "test_boolean_checkbox_preserves_unchanged_saved_values",
        ),
        "tests/test_mount_presets_native.py": (
            "test_preset_switch_save_restart_and_reopen",
            "test_manual_vfs_edits_mark_custom_and_presets_replace_every_field",
            "test_custom_profile_save_and_invalid_edit_cancel",
            "test_clear_cache_setting_restores_default_and_preserves_other_edits",
            "test_recovery_checkbox_cancel_save_and_reopen",
        ),
        "tests/test_remote_question_defaults_native.py": (
            "test_new_question_form_collects_applicable_defaults_and_defers_missing_inputs",
            "test_real_crypt_completed_advanced_fields_skip_the_round_question",
            "test_cancel_preserves_crypt_definition_only_if_setup_has_written_it",
        ),
        "tests/test_remote_setup_native.py": (
            "test_add_remote_displays_native_result_and_keeps_the_main_window",
            "test_cancel_dropbox_edit_with_another_cancel_button",
            "test_optional_overrides_are_advanced_but_required_credentials_stay_visible",
            "test_inline_arbitrary_questions_retry_private_input_and_error_redaction",
        ),
        "tests/test_session_shutdown_native.py": (
            "test_hidden_windows_query_and_safe_retry",
            "test_login_profile_read_failure_releases_shutdown_before_reporting",
            "test_schedule_waits_for_cancelled_session_end",
            "test_open_review_waits_for_cancelled_session_end",
            "test_exit_while_admitted_schedule_validates",
        ),
        "tests/test_temporary_transfer_native.py": (
            "test_temporary_transfer_from_activity_can_refresh_cancel_and_start",
        ),
        "tests/test_transfer_latest_native.py": (
            "test_old_profile_status_and_details_survive_paging",
        ),
        "tests/test_transfers_native.py": (
            "test_native_recorded_errors_are_selectable_after_history_reopen",
            "test_native_real_transfer_profile_preview_confirm_cancel_and_history",
            "test_native_transfer_form_labels_saved_values_and_review",
            "test_native_selectable_review_has_cancel_default",
            "test_native_transfer_context_actions_and_empty_space",
            "test_profile_menu_cancel_cannot_stop_unreported_scheduled_transfer",
            "test_native_start_failure_refreshes_durable_history_without_f5",
            "test_native_defaults_failure_reports_error_without_opening_form",
        ),
    },
    DRIVES: {
        "tests/test_remote_path_limits.py": (
            "test_mount_long_remote_path_and_verify_vfs",
        ),
        "tests/test_mounts.py": (
            "test_real_automatic_drive_round_trip",
            "test_real_pooled_automatic_drive_round_trip",
            "test_webdav_and_crypt_mount_content",
            "test_independent_mounts_pending_stop_and_retained_removal",
            "test_independent_remote_changes_and_config_copies_with_live_mount",
            "test_remote_removal_leaves_running_mount_after_external_edit",
            "test_actual_vfs_modes_and_readonly_enforcement",
            "test_real_failed_mount_start_retains_uncertain_launch",
        ),
        "tests/test_live_rclone_config_integration.py": (
            "test_next_mount_uses_externally_changed_alias",
        ),
        "tests/test_mount_restart.py": ("test_real_automatic_drive_manager_restart",),
        "tests/test_mount_configuration_refresh.py": (
            "test_real_config_edits_preserve_mount_writes_and_recovery",
            "test_large_unrelated_config_edit_preserves_live_mount_recovery",
            "test_new_mount_uses_live_binding_without_touching_file",
            "test_restoring_readable_config_recovers_view_without_regranting_authority",
        ),
        "tests/test_mount_readiness.py": (
            "test_real_pending_write_survives_readiness_exhaustion_and_manual_health_reset",
        ),
        "tests/test_mount_outages_integration.py": (
            "test_delete_during_webdav_upload_keeps_mount_healthy",
            "test_streaming_upload_blocks_unmount",
            "test_live_backend_outage_never_restarts_or_discards_writes",
        ),
        "tests/test_mount_recovery_identity.py": (
            "test_retained_cache_survives_rename_and_rejects_false_clean_stop",
            "test_real_in_place_rclone_update_resumes_retained_writes",
        ),
        "tests/test_mount_recovery_integration.py": (
            "test_delete_during_upload_keeps_mount_healthy",
            "test_live_upload_progress_survives_vfs_stats_timeout",
            "test_upload_completed_during_idle_stats_is_excluded_from_next_period",
            "test_delete_cache_allows_fresh_mount_after_queued_writes",
            "test_unmount_retains_upload_for_next_mount",
            "test_large_vfs_upload_queue_keeps_status_and_retains_run",
            "test_large_cache_can_resume_without_an_exhaustive_scan",
            "test_owned_crash_automatic_recovery_uploads_exact_payload",
            "test_manual_retry_after_manager_restart_replays_retained_cache",
            "test_protection_change_blocks_open_writes_then_rebuilds_launch",
        ),
        "tests/test_scheduling_integration.py": (
            "test_scheduled_transfer_runs_with_independent_mount",
        ),
        "tests/test_login_mounts.py": (
            "test_login_mounts_only_selected_bound_clean_profiles",
            "test_login_changed_default_missing_file_and_cancel_never_redirect",
        ),
        "tests/test_vfs_maintenance_integration.py": (
            "test_real_queue_cache_capability_and_metadata_safety",
        ),
    },
    OAUTH_WITH_DRIVES: {
        "tests/test_remote_oauth.py": ("test_create_oauth_remote_with_active_mounts",),
    },
    OAUTH: {
        "tests/test_live_rclone_config_integration.py": (
            "test_oauth_configuration_is_visible_before_browser_completion",
        ),
        "tests/test_remote_oauth.py": (
            "test_real_oauth_candidate_complete_reauthorize",
            "test_real_oauth_abort_expire_conflict",
            "test_missing_unlock_credential_aborts_authorization_without_downgrade",
        ),
    },
}


def shared_resource(nodeid: str, *, integration: bool, native: bool) -> str | None:
    path, _, function = nodeid.partition("::")
    function = function.split("[", 1)[0]
    if native:
        if function in RESOURCE_TESTS[DESKTOP].get(path, ()):
            return DESKTOP
        for resource, modules in OWNED_WINDOW_TESTS.items():
            if function in modules.get(path, ()):
                return resource
    elif integration:
        for resource in (DRIVES, OAUTH, OAUTH_WITH_DRIVES):
            if function in RESOURCE_TESTS[resource].get(path, ()):
                return resource
    return None
