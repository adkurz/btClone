# Verification

## Structural preparation

The scaffold has no Python application or toolchain. Do not run `uv sync` or
claim Ruff, Pyright, pytest, Babel, Bandit, dependency audit, or Nuitka results
until Phase 1 supplies the locked environment and documented commands.

Current checks from the repository root:

```powershell
git diff --check
git diff --stat
git status --short
rg --files --hidden -g '!.git/**'
```

Additional read-only structural checks verify that:

- Every local Markdown file link resolves, including phase-section anchors.
- PHASE_STATUS.md has exactly ten phase rows, all marked `Not started`.
- AGENTS.md, the plan, and scaffold documentation consistently require CPython
  3.14 x64 and the latest stable wxPython release.
- No application source, dependency manifest/lock, build implementation, runtime
  catalog, or external dependency payload has been introduced.

These checks validate repository preparation, not application behavior.

### Results on 2026-10-13

- `git diff --check`: passed.
- Read-only PowerShell structural checks: all 27 local Markdown links and heading
  anchors resolve; exactly ten phases remain `Not started`; runtime requirements
  are consistent; no implementation or dependency payload files are present.
- Official wxPython news and PyPI were checked: the latest stable release is 4.3.1
  and PyPI lists `wxpython-4.3.1-cp314-cp314-win_amd64.whl`. No dependency has been
  installed or runtime-tested as part of this documentation update.
- New scaffold files contain no trailing whitespace. Existing Markdown hard
  breaks in the plan are preserved.
- `git diff --stat`, `git status --short`, and `rg --files --hidden -g '!.git/**'`:
  reviewed the structural changes. The renamed plan includes the user-confirmed
  runtime policy update; nothing has been staged or committed.
- Application quality, catalog, security, Windows integration, NVDA/JAWS, and
  package checks: not run because their implementations and environment setup
  belong to Phase 1 and later phases.

## Later phase evidence

Phase 1 introduces executable quality/catalog/security/build commands in the
locked environment. Add meaningful regression and negative-path tests with real
behavior. Keep unit orchestration, real integration, manual accessibility, both
UI languages, and packaged acceptance results separate. Use disposable fixtures
and isolated credential namespaces; never use production configs or cloud data.

Follow [the plan's quality gates](IMPLEMENTATION_PLAN.md#10-testing-and-quality-gates)
and record commands and actual outcomes in [PHASE_STATUS.md](PHASE_STATUS.md).
Missing environments remain `Not run`; mocks are not integration evidence.
