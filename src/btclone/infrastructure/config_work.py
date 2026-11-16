"""Private provenance receipts and native lifetime locks for disposable files.

Receipts contain a relative path, purpose, hash and file observation. A live owner
holds a read handle denying deletion; cleanup must hold DELETE access to that
same receipt.
The root lease closes registration/release races across processes. A crash
releases native handles without making a journal's candidate disposable.
"""

import json
import os
import stat
from collections.abc import Generator
from contextlib import contextmanager
from itertools import chain, islice
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import NAMESPACE_URL, UUID, uuid5

import pywintypes
import win32con
import win32file

from btclone.domain.config_work import WorkKind
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import (
    commit_bytes,
    digest,
    opened,
    read,
    read_handle,
    restricted,
    write_private,
)
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, owned_entry
from btclone.infrastructure.paths import prepare_private_directory

if TYPE_CHECKING:
    from btclone.infrastructure.config_repository import ConfigRepository

_owners: dict[Path, tuple[Path, pywintypes.HANDLE, bytes]] = {}


def dispose_empty_rclone_backups(candidate: Path) -> None:
    """Discard only empty rclone backup placeholders in an owned staging directory."""
    with held_directory(candidate.parent):
        for entry in candidate.parent.iterdir():
            suffix = entry.name.removeprefix(candidate.name + ".old")
            if suffix == entry.name or not (suffix.isascii() and suffix.isdecimal()):
                continue
            info = owned_entry(entry)
            if (
                info is not None
                and stat.S_ISREG(info.st_mode)
                and info.st_size == 0
                and restricted(entry)
            ):
                dispose_leaf(entry, expected_sha256=digest(b""))


class WorkFileScan:
    """A forward-only name scan with at most one open directory enumeration."""

    def __init__(self, root: Path) -> None:
        self._entries = self._paths(root)
        self._following: Path | None = None

    @staticmethod
    def _paths(root: Path) -> Generator[Path]:
        for directory in (
            root / "config-work",
            root / "config-runtime",
            root / "config-transactions",
            root / "config-transactions" / "remote-drafts",
            root / "remote-tests",
        ):
            try:
                directory.lstat()
            except FileNotFoundError:
                continue
            with held_directory(directory):
                entries = os.scandir(directory)
            # Keep only the enumeration between pages. Every file inspection
            # and deletion validates the current path independently.
            with entries:
                for entry in entries:
                    if (
                        directory.name == "config-transactions"
                        and entry.name == "remote-drafts"
                    ):
                        continue
                    yield directory / entry.name

    def take(self, size: int) -> tuple[tuple[Path, ...], bool]:
        previous = (self._following,) if self._following is not None else ()
        paths = tuple(islice(chain(previous, self._entries), size))
        self._following = next(self._entries, None)
        return paths, self._following is not None

    def close(self) -> None:
        self._following = None
        self._entries.close()


def work_references(repository: ConfigRepository) -> tuple[set[Path], set[Path]]:
    """Read protected paths and closed-journal context without any credential access."""
    protected: set[Path] = set()
    history: set[Path] = set()
    with repository.connect() as connection:
        for (value,) in connection.execute(
            "SELECT value FROM active UNION ALL SELECT value FROM identities"
        ):
            _binding_paths(json.loads(value), protected)
        for (value,) in connection.execute("SELECT value FROM backups"):
            data = json.loads(value)
            protected.add(Path(data["path"]))
            _binding_paths(data["binding"], protected)
        for (value,) in connection.execute("SELECT value FROM pending"):
            data = json.loads(value)
            if data["candidate"] != "":
                protected.add(Path(data["candidate"]))
            for binding in (data["before"], data["after"]):
                if binding:
                    _binding_paths(binding, protected)
        for (value,) in connection.execute("SELECT value FROM history LIMIT 1000"):
            candidate = json.loads(value)["candidate"]
            if candidate != "":
                history.add(Path(candidate))
    return protected, history


def _binding_paths(binding: dict[str, object], paths: set[Path]) -> None:
    # Corrupt metadata must block cleanup rather than narrow its protection.
    observation = binding["observation"]
    if (
        not isinstance(binding["path"], str)
        or not isinstance(observation, dict)
        or not isinstance(observation.get("target"), str)
    ):
        raise OperationError(Issue.CONFIG_INVALID)
    paths.update((Path(binding["path"]), Path(observation["target"])))


def lease_id(root: Path) -> str:
    """Use one same-user maintenance mutex for this resolved application root."""
    return str(uuid5(NAMESPACE_URL, "btClone-work:" + str(root).casefold()))


def owned_path(root: Path, relative: str, kind: WorkKind) -> Path:
    """Accept only exact application-generated layouts; never follow a receipt path."""
    path = Path(relative)
    parts = path.parts
    identity = ""
    if kind in {WorkKind.AUTH, WorkKind.SEED} and len(parts) == 2:
        prefix, suffix = (
            ("rc-", ".auth") if kind == WorkKind.AUTH else ("empty-", ".conf")
        )
        if (
            parts[0] == "config-runtime"
            and parts[1].startswith(prefix)
            and parts[1].endswith(suffix)
        ):
            identity = parts[1][len(prefix) : -len(suffix)]
    elif kind == WorkKind.DRAFT and len(parts) == 4:
        if (
            parts[:2] == ("config-transactions", "remote-drafts")
            and parts[3] == "candidate.conf"
        ):
            identity = parts[2]
    elif kind in {WorkKind.TEST, WorkKind.TRANSACTION} and len(parts) == 3:
        parent, filename = (
            ("remote-tests", "test.conf")
            if kind == WorkKind.TEST
            else ("config-transactions", "candidate.conf")
        )
        if parts[0] == parent and parts[2] == filename:
            identity = parts[1]
    try:
        if str(UUID(identity)) != identity:
            raise ValueError
    except ValueError as exc:
        raise OperationError(Issue.CLEANUP) from exc
    return root / path


def fingerprint(path: Path, *, require_private: bool = False) -> tuple[str, str]:
    """Read bounded bytes through a single held, nonlinked file identity."""
    with opened(path) as handle:
        if require_private and not restricted(path):
            raise OperationError(Issue.CLEANUP)
        info = win32file.GetFileInformationByHandle(handle)
        return digest(read_handle(handle)), repr(
            tuple(info[i] for i in (0, 1, 3, 4, 5, 6, 7, 8, 9))
        )


def receipt_path(root: Path, path: Path) -> Path:
    """Bind each generated work path to exactly one provenance/owner lock."""
    identity = uuid5(NAMESPACE_URL, str(path.relative_to(root)).casefold())
    return root / "config-work" / f"{identity}.json"


def register(
    root: Path,
    path: Path,
    kind: WorkKind,
    *,
    contents: bytes | None = None,
) -> None:
    """Track an owned file and optionally create it under the work lease."""
    relative = str(path.relative_to(root))
    if owned_path(root, relative, kind) != path:
        raise OperationError(Issue.CLEANUP)
    with config_lease(lease_id(root)):
        if path in _owners:
            raise OperationError(Issue.CLEANUP)
        directory = root / "config-work"
        prepare_private_directory(directory)
        if contents is not None:
            prepare_private_directory(path.parent)
            write_private(path, contents)
        receipt = receipt_path(root, path)
        data = json.dumps(
            {"path": relative, "kind": kind.value, "fingerprint": fingerprint(path)}
        ).encode()
        write_private(receipt, data)
        with held_directory(directory):
            handle = win32file.CreateFile(
                str(receipt),
                win32con.GENERIC_READ,
                win32con.FILE_SHARE_READ,
                None,
                win32con.OPEN_EXISTING,
                0x00200000,
                None,
            )
        _owners[path] = receipt, handle, data


def release(root: Path, path: Path) -> None:
    """Release ownership even after failed cleanup; retain provenance for review."""
    with config_lease(lease_id(root)):
        owner = _owners.pop(path, None)
        if owner:
            receipt, handle, data = owner
            handle.Close()
            try:
                path.lstat()
            except FileNotFoundError:
                dispose_leaf(receipt, expected_sha256=digest(data))
            else:
                raw = json.loads(data)
                raw["fingerprint"] = fingerprint(path)
                updated = json.dumps(raw).encode()
                commit_bytes(receipt, digest(data), updated)
        else:
            try:
                path.lstat()
            except FileNotFoundError:
                receipt = receipt_path(root, path)
                try:
                    receipt.lstat()
                except FileNotFoundError:
                    return
                data = read(receipt)
                raw = json.loads(data)
                if owned_path(root, raw["path"], WorkKind(raw["kind"])) != path:
                    raise OperationError(Issue.CLEANUP) from None
                dispose_leaf(receipt, expected_sha256=digest(data))


@contextmanager
def tracked(root: Path, path: Path, kind: WorkKind, contents: bytes) -> Generator[None]:
    """Release the native owner lock on every exit, retaining failed-cleanup evidence."""
    register(root, path, kind, contents=contents)
    try:
        yield
    finally:
        release(root, path)


@contextmanager
def idle_receipt(path: Path) -> Generator[pywintypes.HANDLE]:
    """Deny new owners/receipt replacement until deletion finishes."""
    with held_directory(path.parent):
        try:
            handle = win32file.CreateFile(
                str(path),
                win32con.GENERIC_READ | win32con.DELETE,
                win32con.FILE_SHARE_READ,
                None,
                win32con.OPEN_EXISTING,
                0x00200000,
                None,
            )
            try:
                info = win32file.GetFileInformationByHandle(handle)
                if (
                    info[0]
                    & (
                        win32con.FILE_ATTRIBUTE_DIRECTORY
                        | win32con.FILE_ATTRIBUTE_REPARSE_POINT
                    )
                    or info[7] != 1
                ):
                    raise OperationError(Issue.CLEANUP)
                yield handle
            finally:
                handle.Close()
        except pywintypes.error as exc:
            raise OperationError(Issue.CLEANUP) from exc
