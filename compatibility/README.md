# External rclone compatibility

The integration baseline is **rclone 1.75.2 Windows amd64**, used for controlled
configuration, recovery, remote/Crypt/OAuth-peer, mount, transfer, scheduling
and VFS workflows. The older **1.75.1 Windows amd64** is retained as a reviewed
test fixture for executable-update recovery; see the
[fixture prerequisites](../docs/TESTING.md#real-integration-and-packaging).
These baselines do not certify the current source or a new package.

Selected executables require real file, architecture, identity and bounded
version checks, followed by the requested operation's capability and protection
prerequisites. The baseline is not an upstream minimum or a numeric runtime
cutoff. Older, newer and unlisted versions are not automatically rejected.
No executable is silently replaced, updated or downgraded.

Follow [current verification](../docs/TESTING.md) for beta/release checks.
Record newly tested versions with the date, source revision, operation scope,
source/protection cases, failures/skips and artifact identity. Keep the build
manifest, complete portable inventory, ZIP checksum and actual smoke/manual
results. Missing live-provider, screen-reader, login, symlink or clean-machine
results remain unrun; see [known limitations](../docs/KNOWN_LIMITATIONS.md).

The retired registry and historical reports have been removed. Checks and
packages use no phase validator or compatibility-registry resource. Portable
inventory verification covers every shipped file, including notices, SBOM and
the build manifest; it is not a publisher signature or release acceptance.
