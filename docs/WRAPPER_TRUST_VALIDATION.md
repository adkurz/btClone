# Connection-test wrapper trust correction

Date: 2026-10-15. Scope: audit finding A1 only. Findings A2 (imported Crypt boolean
values) and A3 (provider-name display) remained open at this report's completion.
A2's former option ban is superseded by the user's rclone-authority decision; see
[current behavior and evidence](RCLONE_OPTION_AUTHORITY_VALIDATION.md)
and [current phase status](PHASE_STATUS.md). No later phase is implemented.

## Behavior and implementation

Every connection test now resolves the selected dependency path before creating
a test snapshot or listing controller. The existing bounded graph understands
the verified single-target semantics of Crypt, alias and chunker. Unknown
providers/wrappers, inline expressions, ambiguous relationships, missing targets
and cycles on the selected path are rejected with `REMOTE_DEPENDENCY`. This
includes an existing `union` definition even when rclone itself supports it.
No backend is contacted to discover its semantics.

Each resolved node passes the existing secure-option policy before listing.
Nested SFTP therefore requires known-hosts or pinned-host-key configuration and
cannot enable external SSH commands. A valid independent local/SFTP connection
remains testable when another definition has uncertain semantics. Rename/delete
retain their stricter whole-graph validation; no mutation safeguard is relaxed.
Existing graph size and reference-work limits still apply to the configuration
as a whole.

The change is in `application/remote_testing.py` and `domain/remote_graph.py`.
The existing selectable native error uses an updated English/German explanation
that applies to connection tests as well as dependency changes. No widget,
focus, credential-storage, source-selection or configuration-protection behavior
is changed. Source configuration bytes are preserved during tests.

## Regression evidence

The new real-rclone regression first failed against the original implementation:
`test_unknown_wrappers_and_nested_untrusted_sftp_never_contact_backend` did not
raise for the unsupported `union` wrapper (1 failed, 9 deselected in 11.01s).
The log is retained in ignored `target/wrapper-trust-red.log`.

The permanent tests use isolated configurations and an actual loopback SFTP
server with a connection-observation event. They cover:

- All three configuration sources and both protection modes: direct `union`,
  alias-to-`union`, direct untrusted SFTP and nested Crypt/chunker/alias/SFTP
  reject before `operations/list`, snapshot creation or server contact. A safe
  local listing still succeeds and source bytes/protection remain unchanged.
- Both protection modes: the complete verified nested SFTP chain succeeds with
  unrelated unknown wrappers present; an empty known-hosts file produces an
  actual trust failure. An imported external SSH command is rejected before
  listing or server contact.
- Domain tests: selected-path uncertainty, missing nodes, cycles and unverified
  providers are rejected. Unrelated uncertainty does not prevent safe lineage
  resolution, while whole-graph mutation validation remains blocked.

Plaintext fixtures prohibit credential-store access. No production config,
cloud account, external SSH command or global trust store is used.

## Verification status

Ruff lint/format, Pyright (zero errors/warnings), Babel catalog validation and
compilation (420 messages) passed. The focused command from
[TESTING.md](archive/TESTING_THROUGH_2026-11-04.md#connection-test-dependency-and-trust-regression) passed
**106 tests in 1,226.29s (20:26)**, including all 10 new real-rclone/SFTP tests
and the added graph cases. Log: `target/wrapper-trust-focused.log`.
`uv run --locked python scripts/check.py` passed (exit 0): **867 passed, one
native privilege skip in 3,109.85s (51:49)**. Coverage is **5,769/6,193 (93.15%)**;
all 60 non-UI modules with executable statements meet at least 95%, and the
complete production inventory is enforced. The changed `remote_testing.py`
(55/55) and `remote_graph.py` (107/107) both have 100% measured line coverage.
Ruff lint/format (217 files), strict Pyright, compatibility policy, all 420
catalog messages, Bandit (zero medium/high findings; eight existing low hints)
and dependency audit (no known vulnerabilities) passed.

Evidence: `target/wrapper-trust-check-final.log`, its exit marker,
`target/coverage.json` and `coverage.xml`. The sole skip was independently
confirmed with
`uv run --locked pytest -q -rs tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change`:
one skip in 0.75s, Windows error 1314 (native symlink privilege unavailable).
Log: `target/wrapper-trust-native-skip.log`. No source/test requirement was
weakened to bypass this host limitation.

`uv run --locked python scripts/package.py --smoke --output-dir dist/wrapper-trust-2026-10-15-final`
passed (exit 0). The fresh PyInstaller Onedir contains 1,964 files, a complete
`_internal` and no bundled rclone/WinFsp. Two language starts, three damaged-catalog
starts, four plaintext and four encrypted configuration starts, password-helper
rejection/cross-identity checks and four remote metadata/identity restart probes
passed against external rclone 1.75.2. This is automated development-machine
evidence; it does not establish manual release acceptance or a packaged wrapper
connection test.

Evidence: `target/wrapper-trust-package-final.log`,
`dist/wrapper-trust-2026-10-15-final/package-evidence.json` and its referenced
`target/phase3-package-1f1f33fa-7132-49c5-b53c-b049c6955631/package-config-evidence.json`.
This final build supersedes the initial `wrapper-trust-2026-10-15` build, whose
new English hint still used the disallowed product term "Connection tests".
The initial aggregate gate was interrupted after that terminology failure;
the hint now uses "Remote tests", and all 15 localization regressions pass.
The test was retained unchanged. The final full-gate result above verifies the
corrected terminology. Only the abandoned workspace from the interrupted run
was removed after checking its exact path and lack of a live owner; it contained
no registered credential references. Unrelated retained workspaces were preserved.

`git diff --check` passed. All 94 local Markdown file references in the affected
documentation resolve; this checks files, not external URLs or section anchors.

Fresh physical-keyboard NVDA/JAWS, scaling/high contrast, fresh login and
clean-machine acceptance are not performed by these automated tests. Previously
recorded user acceptance is retained. **A1 is resolved; Phase 4 returns to its
agreed acceptance scope.** Manual release gates remain separate. Phase 5 remains
blocked by A2 and its pending manual/live-account acceptance at this report's
completion. The subsequent option-authority decision linked above supersedes
that former policy blocker; Phase 5 manual/live-account acceptance and A3 remain open.
