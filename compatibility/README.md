# External-rclone compatibility evidence

[rclone.json](rclone.json) records actual Phase 1 discovery evidence, not a
bundled pin. Real external Windows x64 rclone 1.75.1 was tested with bounded
version probes and restart/selection tests. Other binaries must pass the same
operation-specific probes; a different version is not rejected solely by number.

No configuration, encryption, authenticated RC or mounting baseline is claimed.
Later phases must extend this file with actual integration evidence. Approved
installation artifacts belong to Phase 2; neither dependency may be bundled.
