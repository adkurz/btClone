# Project status

The user accepted Phase 10 on **2026-11-04**. All ten implementation phases
are complete under the agreed scope. The subsequently authorized
[Bisync extension](BISYNC.md) is implemented. Current work is general bug fixes
and preparation for the first beta test; no additional feature phase is authorized.
The project version is **1.0.0rc1**.

Phase acceptance does not publish a release, certify a later source revision or
package, or supply unreported manual test results. New build and portable
manifests retain pending release acceptance. Beta/release verification belongs
to the actual source revision and artifact; follow [Testing](TESTING.md).

The [implementation plan](IMPLEMENTATION_PLAN.md) remains the authoritative
product specification. [Architecture decisions](adr/README.md) explain the
implementation boundaries; [known limitations](KNOWN_LIMITATIONS.md) retain
current restrictions and unresolved verification concerns. Dependencies are
detected and explicitly selected, installed and maintained outside btClone.

Historical phase, audit, accessibility and validation reports and archive
snapshots have been removed at the user's request. Keep current requirements,
procedures and blockers in the documents above, and record new verification in
the changelog and the tested artifact's local evidence rather than adding
another documentation archive. No phase validator or compatibility registry
participates in current checks or builds.
