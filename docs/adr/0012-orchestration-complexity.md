# 0012: Separate orchestration stages and enforce a complexity budget

Date: 2026-11-01. The user authorized correcting code-review problem 5 after
the obsolete-code cleanup. This is a behavior-preserving refactor, not a new
phase or new runtime policy. Verification is recorded in
[Testing](../archive/TESTING_THROUGH_2026-11-04.md#orchestration-complexity).

The audit identified 18 production C901 diagnostics above 15, including nested
worker functions. Keep the existing worker, modal ownership, workload guards,
source identity, cancellation, consent and recovery contracts. Do not replace
guards with a generic rule engine or spread native handle ownership between
new workers. Extract stages along existing decision/effect boundaries:

- Mount start validates source/backend/recovery inputs before acquiring
  reservations. A private typed result carries those exact inputs into launch;
  it excludes secret-bearing definitions from repr. Readiness observation stays
  inside the owner's failure/cleanup scope. Live supervision can revoke replay
  but cannot restart a live process; exited recovery spends durable retry intent
  before starting a child, as before.
- Scheduling persists newly observed success events before dispatch guards,
  and chooses occurrence identities separately from durable claims. Clock-rule
  rebasing, approval validation and transaction/launch ordering are unchanged.
- Per-preflight endpoint resolution owns only that preparation's local roots
  and remote lineage evidence. Resolve data roots before backups so Bisync state
  identity continues to exclude backup-only paths. Its private context also
  excludes secret-bearing definitions from repr. Candidate remote mutations
  remain inside their private RC scope and compare complete definitions before
  publication.
- Probe draining borrows the original stdout stream and original deadline;
  run_probe still owns the process tree, final wait and stream close. Activation
  handshake handling stays on the issuing listener thread with its original
  overlapped object and wait/cancellation routine. RC response classification is
  separate from bounded transport and its finally-based cookie cleanup.
- Typed CLI arguments are built independently of TransferProcess. Report and
  diagnostic parsers run under the same original reader lock; line caps,
  redaction, review invalidation and continued draining are unchanged.
- GUI worker outcomes are classified independently of logging and delivery.
  Configuration readback still precedes operation callbacks, followed by the
  separate Activity storage status. FIFO/modal-depth and fair polling fixes
  remain intact. Native table rows and focus identities are retained while
  schedule/metric cells refresh. Detail and recovery text preserve exact EN/DE
  output, including live configuration-conflict guidance and exit-code omission
  in reviews.

Enable C901 with a maximum McCabe complexity of 15 for production Python through
the existing Ruff gate. Test matrices and local verification scripts are outside
this new production budget; all previous lint rules still apply. There are no
production complexity suppressions. New functions must fit this budget instead
of accumulating another broad exception.

Existing documented module-size exceptions for resource/UI owners remain scoped
to those owners; this change does not relocate native resource ownership merely
to meet a line count. Transfer argument construction leaves the process module,
and result classification leaves the central GUI controller. Other new stages
remain beside the state they operate on, with explicit types and docstrings.
There is no schema, credential backend, dependency-lock or reachable UI change.
Catalog updates refresh source references only; accessibility and physical
screen-reader/package acceptance remain separate from automated evidence.
