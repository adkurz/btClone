# Test boundary

No application tests exist yet. Add unit, integration, security, accessibility,
and fixture subdirectories only as their real tests arrive, following
[TESTING.md](../docs/TESTING.md) and the implementation plan.

Fakes and recorded responses belong only in tests. Integration fixtures use
disposable files, isolated test accounts, and unique credential namespaces.
Dependency/driver installation testing requires disposable Windows environments.
Keep secret-bearing fixture files out of version control and release artifacts.
