"""Typed Bisync overrides. Empty values delegate to the selected rclone."""

from dataclasses import dataclass, fields

PREFERENCES = ("none", "path1", "path2", "newer", "older", "larger", "smaller")
RESYNC_MODES = ("default", *PREFERENCES[1:])


@dataclass(frozen=True)
class BisyncOptions:
    """No recommended presets: rclone owns comparison, conflicts and recovery."""

    max_delete: int | None = None
    conflict_resolve: str = ""
    conflict_loser: str = ""
    conflict_suffix: str = ""
    compare: str = ""
    check_sync: str = ""
    check_access: bool = False
    check_filename: str = ""
    resilient: bool = False
    recover: bool = False
    force: bool = False
    create_empty_src_dirs: bool = False
    remove_empty_dirs: bool = False
    no_cleanup: bool = False
    ignore_listing_checksum: bool = False
    no_slow_hash: bool = False
    slow_hash_sync_only: bool = False
    download_hash: bool = False
    max_lock: str = ""

    def __post_init__(self) -> None:
        if self.max_delete is not None and (
            type(self.max_delete) is not int or not 0 <= self.max_delete <= 100
        ):
            raise ValueError("Bisync deletion percentage must be between 0 and 100")
        for key, choices in (
            ("conflict_resolve", PREFERENCES),
            ("conflict_loser", ("num", "pathname", "delete")),
            ("check_sync", ("true", "false", "only")),
        ):
            if getattr(self, key) not in ("", *choices):
                raise ValueError("Invalid Bisync choice")
        for item in fields(self):
            value = getattr(self, item.name)
            if item.type is bool and type(value) is not bool:
                raise ValueError("Invalid Bisync switch")
            if item.type is str and (
                type(value) is not str
                or len(value) > 1024
                or any(ord(c) < 32 for c in value)
            ):
                raise ValueError("Invalid Bisync option")
        if self.compare and (
            len(set(self.compare.split(","))) != len(self.compare.split(","))
            or not set(self.compare.split(",")) <= {"size", "modtime", "checksum"}
        ):
            raise ValueError("Invalid Bisync comparison")

    def arguments(self) -> list[str]:
        """Return only explicit overrides; no shell or arbitrary flag input."""
        result: list[str] = []
        for item in fields(self):
            value = getattr(self, item.name)
            flag = "--" + item.name.replace("_", "-")
            if type(value) is bool:
                if value:
                    result.append(flag)
            elif value is not None and value != "":
                result.extend((flag, str(value)))
        return result
