"""Build typed transfer CLI options without touching processes or retained state."""

from btclone.domain.transfers import TransferKind, TransferRun


def _backup_directory(root: str, run_id: str) -> str:
    """Keep the per-run directory relative to the selected backup root."""
    # A bare remote ends in a colon. On SFTP, adding a slash here would
    # redirect the backup from the user's home to the server filesystem root.
    if root.endswith(":"):
        return root + run_id
    return root.rstrip("/\\") + "/" + run_id


def arguments(
    run: TransferRun,
    source: str,
    destination: str,
    backup: str,
    *,
    source_backup: str = "",
    bandwidth: int | None = None,
) -> list[str]:
    """Only typed options; never accept a user-supplied command or backend override."""
    p = run.profile
    result = [
        p.kind.value,
        source,
        destination,
        "--use-json-log",
        "--stats",
        "1s",
        "--stats-log-level",
        "NOTICE",
        "--log-level",
        "NOTICE",
    ]
    result += _kind_arguments(run, source_backup)
    # High-level replay duplicates combined reports and would bypass fresh review.
    # All tuning options are omitted unless the user explicitly saved a value.
    for flag, value in (("--transfers", p.transfers), ("--checkers", p.checkers)):
        if value is not None:
            result += [flag, str(value)]
    if run.preview and p.kind == TransferKind.MOVE:
        result += ["--disable", "DirMove"]
    if run.preview:
        result.append("--dry-run")
    if p.kind == TransferKind.SYNC and not run.preview and p.max_delete is not None:
        result += ["--max-delete", str(p.max_delete)]
    rate = p.bandwidth if bandwidth is None else bandwidth
    if rate is not None:
        result += ["--bwlimit", str(rate) + "B"]
    if p.checksum:
        result.append("--checksum")
    else:
        # A saved false remains false even if a future rclone changes its default.
        result.append("--checksum=false")
    if backup:
        # A distinct directory for every actual run retains previous versions.
        result += [
            "--backup-dir2" if p.kind == TransferKind.BISYNC else "--backup-dir",
            _backup_directory(backup, run.run_id),
        ]
    if p.includes and p.excludes:
        # Rclone groups --include and --exclude by flag type. Ordered rules
        # make the first matching exclusion win and retain the include fallback.
        for prefix, patterns in (("-", p.excludes), ("+", p.includes)):
            for pattern in patterns:
                result += ["--filter", f"{prefix} {pattern}"]
        result += ["--filter", "- /**"]
    else:
        for flag, patterns in (("--include", p.includes), ("--exclude", p.excludes)):
            for pattern in patterns:
                result += [flag, pattern]
    return result


def _kind_arguments(run: TransferRun, source_backup: str) -> list[str]:
    """Keep Bisync defaults and one-time resync separate from directional reports."""
    p = run.profile
    result: list[str] = []
    if p.kind == TransferKind.BISYNC:
        result += p.bisync.arguments()
        if run.bisync_resync:
            result.append("--resync")
            if run.bisync_resync != "default":
                result += ["--resync-mode", run.bisync_resync]
        if source_backup:
            result += ["--backup-dir1", _backup_directory(source_backup, run.run_id)]
    elif run.preview:
        result += ["--combined", "-", "--retries", "1"]
    return result
