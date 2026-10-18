# Retained mount cache identity — 2026-10-18

Historical evidence: the later user-directed
[rclone recovery/update policy](MOUNT_RCLONE_UPDATE_VALIDATION.md) supersedes the
historical launch-fingerprint and legacy-run gates described below. Current
recovery requires neither a matching definition/token/executable fingerprint nor
historical metadata missing from old records. Actual cache-path safety remains.

This focused correction addresses A3, the first user-facing finding in the
[Phase 6 audit](PHASE6_AUDIT_2026-10-18.md). A1/A2 remain outside this change.

Recovery now checks a durable fingerprint of the original contacted definitions,
profile, executable and location context before rclone can replay writes. It
records rclone's actual inner data/metadata paths and refuses a different or
missing namespace, even when its new counters report zero. Renames affecting a
retained profile or its underlying wrappers are blocked until verified clean stop.
Cache files and recovery intent survive every rejected operation.

Schema 1 upgrades without deleting profiles/runs or inventing old identity.
Schema 2 is not readable by older application builds; those fail closed rather
than dropping the new recovery metadata. Only disposable databases were migrated
during verification.
Legacy uncertain runs require separate manual recovery. Changed tokens and other
contacted options fail closed; only descriptions and unrelated remotes are ignored.
No passwords/backend secret values enter the identity table or error messages.
Plaintext still uses neither keyring nor the password helper; encrypted tests use
isolated Windows Credential Manager references and the existing scoped helper.
The new explanation is localized in English/German and uses existing native,
selectable error presentation. No new controls or focus changes are introduced.

## Verification

Environment: CPython 3.15.0 x64, wxPython 4.3.2, external rclone 1.75.2 and
WinFsp 2.1.25156.0 on the existing unelevated Windows development session.
Test configurations, backend folders, mountpoints, databases and encrypted
credential namespaces are isolated fixtures.

The dedicated regression command passed **48 tests in 315.48s**:

```powershell
uv run --locked pytest -v --no-cov tests/test_mount_identity.py tests/test_mount_recovery_identity.py
```

It includes six real source/protection combinations. Each measures a queued file,
force-stops only its own mount, rejects direct and transitive manager renames,
and rejects an independently renamed underlying backend with the profile UUID
still intact. It then rejects a changed wrapper destination, verifies unchanged
retained payload/metadata and recovery intent, restores the original definitions,
resumes through rclone and reads the exact file back at the original backend.
Only a verified normal stop clears the record and releases the rename guard.
Unrelated renames remain usable. Plaintext fixtures fail on any keyring access;
encrypted launches use the scoped password helper.

The final boundary/store command, including the later Windows case-equivalence
check, passed **43 tests in 5.94s**:

```powershell
uv run --locked pytest -q --no-cov tests/test_mount_identity.py
```

These cover legacy migration, mismatched launch inputs (including tokens/unknown
fields), changed/absent namespaces with zero counters, corrupt/recursive/binary
records, transactional rollback, path escape and long Unicode round trips.
No clear observation or clean stop is invented for an unverified namespace.

The broader documented quick gate additionally exercises crash workers,
drive/folder/source/protection/VFS matrices, real WebDAV/Crypt mounts, native
English/German startup/resume/errors, final configuration delivery and nested
Crypt rename compatibility:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_identity.py tests/test_mount_recovery_identity.py tests/test_mount_restart.py tests/test_mount_restart_native.py tests/test_mounts.py tests/test_mount_native.py tests/test_mount_configuration_delivery.py tests/test_ui_errors.py tests/test_phase5_remotes.py::test_crypt_nested_graph_modes_sources
```

**Passed:** 849 fast tests (34.92s), then **144 selected tests** (1,528.84s,
25:28), Ruff lint/format, strict Pyright (zero errors), rclone policy,
512-message German catalog validation/compilation and Bandit (zero medium/high;
12 low findings). Log: `target/mount-recovery-identity-check.log`.

The final source was also checked with the ordinary fast gate:

```powershell
uv run --locked python scripts/check.py --quick
```

**Passed:** **854 fast tests** (36.85s), the same static/policy/512-message
catalog checks and Bandit (zero medium/high). Log:
`target/mount-recovery-identity-final-quick.log`.
The dedicated 48-test log is
`target/mount-recovery-identity-final-regressions.log`; the final 43-test log is
`target/mount-recovery-identity-store-tests.log`. Counts overlap and must not be
summed as distinct tests.

The retained-location failure matrix was repeated after adapting its historical
automatic-target fixtures to carry matching fingerprints. All **12 cases passed
(5.57s)**, so target/cache/reservation failures are still exercised beyond the
new identity guard:

```powershell
uv run --locked pytest -q --no-cov tests/test_mount_restart.py::test_failed_resume_preserves_original_intent_and_cache
```

Final diff whitespace validation passed. There are no commits or publication.

Development attempts initially caught strict JSON typing and German terminology
errors; both were corrected. Oversized generated pytest case IDs also caused
Windows fixture setup errors. Explicit bounded IDs fixed the harness; the clean
48-test repeat and final 43-test boundary run above passed. No test was skipped or
weakened to resolve those failures.

## Limits

This is a focused safety correction, not Phase 6 acceptance or Phase 7 recovery
automation. The previous full gate's F2 targeting failure, snapshot-cleanup
observation and native-link skip remain recorded; a quick gate does not supersede
them or establish full coverage/dependency/package acceptance. Fresh package,
Explorer, NVDA/JAWS, scaling/high contrast and clean-machine checks are not inferred.
No production configuration, credential namespace, cloud data or cache is used.

Neither generic metadata nor an unchanged fingerprint proves that external
credential/key files, a server's account mapping or cloud content stayed unchanged.
Recovery still requires reviewed original endpoints and explicit replay consent.
Previously orphaned data with an already-cleared marker cannot be reconstructed
automatically. No SQLite/cache deletion or namespace relocation is a repair path.
