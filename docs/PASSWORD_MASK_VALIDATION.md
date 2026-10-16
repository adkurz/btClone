# Native existing-password editing — 2026-10-16

## Behavior

The clarified request supersedes the separate read-only mask. Existing passwords
now populate their own native `wx.TextCtrl` with `wx.TE_PASSWORD`. Windows retains
the protected Edit role; `EM_SETPASSWORDCHAR` selects literal asterisks. There is
no extra saved-password label, display or keyboard stop. Native selection,
partial edits, paste, scrolling and undo apply. No placeholder mask can be saved
accidentally: changed-only submission compares the real initial/current values.
Reverting to the original omits the field. An all-asterisk password is ordinary
input. Clearing a loaded optional password removes it; required-field defaults
must still validate. Empty/absent and unsupported passwords have German/English
guidance. Unsupported values stay blank and preserved unless replaced or removed
explicitly through Details. Other private/token fields retain blank preservation.

Windows Edit uses UTF-16 units for positions and mask glyphs. Most characters
produce one asterisk; a supplementary character such as an emoji produces two.
The password itself roundtrips unchanged, without normalization. This is the
native protected-control behavior, rather than a custom password renderer.

The worker decodes the existing public rclone obscure format into a separate,
repr-excluded `RemoteEditor.passwords` map. Ordinary editor values and diagnostics
remain secret-free. The map is used only to fill protected password inputs.
Review/status/help never interpolate a password. Controls, initial-value copies,
model password maps and pending parameters are cleared when disposing the form;
Python/native memory cannot be guaranteed to be securely erased. No new secret
files, CLI arguments, logs, SQLite fields or credential-store access are added.
Plaintext configs still require no keyring; encrypted configs retain their
Windows Credential Manager/helper policy and protection. Existing config files,
revisions, backups, conflict checks and explicit draft Save remain unchanged.

The decoder accepts canonical rclone raw URL-safe base64/AES-CTR/UTF-8. Invalid,
over-limit and NUL/CR/LF-bearing values are unsupported for the single-line
native input and remain concealed. Obscure has no integrity authentication; this
is a format interpretation, not proof that a password is valid. The existing
`cryptography==50.0.2` runtime dependency and package notices remain.

Create the password control empty, set its native maximum to 131,074 UTF-16 units
and then call `ChangeValue`. Two additional native units beyond the largest valid value retain an over-limit
sentinel so an oversized supplementary-character paste cannot be truncated into
an accepted password (the actual native maximum is 131,074 units).
The initial experiment passing a 65,536-character
password to the constructor reproduced Windows heap corruption (0xc0000374).
The corrected filling sequence passes the long-value native regression. The
password validator still limits replacements to 65,536 Unicode code points.
Native password undo can discard deleted text, so tests separately verify
partial replacement/reversion and undoing a new insertion.

Main files: `infrastructure/remote_password.py`, `application/remote_editing.py`,
`domain/remotes.py`, `ui/option_input.py`, `ui/remote_form.py`, gettext catalogs,
tests and this documentation. The previous password-length-only helper and the
separate saved-password controls/catalog captions are removed.

## Verification

- `uv run --locked pytest -q --no-cov tests/test_password_mask_native.py
  tests/test_remote_password.py`: **22 passed in 5.07s**, covering English/German,
  native protected style/asterisk glyph, a single adjacent labelled password
  input, real partial edits, reverting/undo, clearing/required validation,
  asterisks, long values, Unicode and real rclone obscure compatibility/negatives.
- A real native position probe for an emoji returned UTF-16 character positions
  `[4, 9, -1]`, confirming two native mask positions. No code-point glyph-count
  guarantee is claimed for the standard Windows control.

- `uv run --locked python scripts/check.py --quick --tests
  tests/test_password_mask_native.py tests/test_remote_password.py
  tests/test_remote_edit_values.py tests/test_remote_assistant.py
  tests/test_remote_setup_native.py tests/test_phase5_password_steps.py`: passed,
  **600 fast tests** and **84 selected cases in 433.15s**. Real edit/readback,
  unchanged-password preservation, OAuth/password continuation, deferred Save,
  Back/Cancel and source/protection cases passed. Log:
  `target/password-in-field-check.log`.
- `uv run --locked pytest -q --no-cov tests/test_password_edit_roundtrip.py`:
  **six passed in 170.04s**, covering every source/protection combination and
  English/German forms. Partial Unicode replacements and all-asterisk values
  save exactly; discarded drafts leave live bytes unchanged; optional clearing
  removes the definition's password. Plaintext fixtures reject keyring access.
  Log: `target/password-in-field-roundtrip.log`.
- `uv run --locked pytest -q --no-cov tests/test_password_mask_native.py`:
  **16 passed in 2.63s** on the final native length limit, including a new
  over-limit supplementary-character insertion that must fail validation.
  Log: `target/password-in-field-native-final.log`.
- `uv run --locked python scripts/check.py --quick`: passed on the final tree,
  **600 fast tests in 6.09s**, Ruff lint/format (238 files), strict Pyright
  (zero errors/warnings), rclone policy, validation/compilation of **422 German
  messages**, and Bandit (zero medium/high findings, nine low hints). The one
  additional low B105 hint is the empty-string comparison for `saved_password`,
  not a hardcoded credential; it is reviewed without a suppression. Full JSON
  evidence is `target/password-in-field-bandit.json`.
  Log: `target/password-in-field-final-quick.log`.

- `uv run --locked python scripts/package.py --smoke --output-dir
  dist/password-field-final-2026-10-16`: passed, **1,982 files**, English/German
  discovery and catalog recovery, four starts per config protection mode,
  helper rejection/cross-identity, four remote metadata probes and four identity
  restart probes. External rclone/WinFsp remain excluded. Log:
  `target/password-in-field-final-package.log`.
- `uv run --locked python scripts/package.py --check-only
  dist/password-field-final-2026-10-16/btClone`: passed after smoke checks,
  **1,982 files**. Manual packaged password-field acceptance remains separate.
- `git diff --check`: passed; changes remain uncommitted.

The locked environment is
CPython **3.15.0 x64**, wxPython **4.3.2**, external rclone **1.75.2**.
The dependency audit was not repeated for this interaction correction; versions
are unchanged from the earlier successful audit recorded in
`target/password-mask-audit.log`.

## Acceptance boundary

Fresh physical-keyboard, NVDA/JAWS, scaling/high-contrast, clean-machine and live
cloud-account acceptance remain unrun. Verify protected password speech without
plaintext exposure, first focus, partial edits, Back/revert, clearing, explicit
removal and Cancel in both languages and the package. Full coverage acceptance
is not rerun for this bounded correction. Phase scope is unchanged; Phase 5
remains **Implementation complete — acceptance pending**. The separate
runtime-update main-window focus finding remains unresolved. Prior separate-mask
package/test logs do not establish acceptance of this changed interaction.
