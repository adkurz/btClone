"""Application storage with separate ordinary-state and sensitive-artifact policies."""

import ctypes
import stat
from ctypes import wintypes
from pathlib import Path

import pywintypes
import win32api
import win32con
import win32file
import win32security

from btclone.domain.models import Issue, OperationError


def application_directory(root: Path, *, suffix: str = "") -> Path:
    """Select btClone storage without inspecting other product directories.

    Existing btClone roots need to be usable directories;
    unreadable storage must not be treated as an absent installation.
    """
    current = root / ("btClone" + suffix)
    if _storage_exists(current):
        prepare_directory(current)
    return current


def user_sid() -> str:
    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
    )
    try:
        sid, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
        return win32security.ConvertSidToStringSid(sid)
    finally:
        token.Close()


def private_descriptor() -> pywintypes.SECURITY_DESCRIPTOR:
    """An inheritable protected DACL: current user and SYSTEM only."""
    return win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"D:P(A;OICI;FA;;;{user_sid()})(A;OICI;FA;;;SY)",
        win32security.SDDL_REVISION_1,
    )


def state_directory() -> Path:
    """Use the Windows known folder, not a possibly hostile environment override."""
    buffer = ctypes.create_unicode_buffer(32768)
    folder_path = ctypes.WinDLL("shell32", use_last_error=True).SHGetFolderPathW
    folder_path.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
    ]
    folder_path.restype = ctypes.c_long
    if folder_path(None, 0x001C, None, 0, buffer) != 0:
        raise OperationError(Issue.STATE_STORAGE)
    root = Path(buffer.value)
    return application_directory(root)


def private_config_directory() -> Path:
    """Optional managed files use the real roaming known folder, never discovery."""
    buffer = ctypes.create_unicode_buffer(32768)
    api = ctypes.WinDLL("shell32", use_last_error=True).SHGetFolderPathW
    api.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
    ]
    api.restype = ctypes.c_long
    if api(None, 0x001A, None, 0, buffer) != 0:
        raise OperationError(Issue.STATE_STORAGE)
    return application_directory(Path(buffer.value))


def prepare_directory(path: Path) -> None:
    """Create ordinary local state without imposing ownership or filesystem policy.

    Existing permissions and directory links are preserved. Actual reads/writes
    report access failures in their adapters; no disposable write probe is used.
    Sensitive artifacts must opt into their separate directory/file protection.
    """
    try:
        if not path.is_absolute() or str(path).startswith("\\\\"):
            raise OperationError(Issue.STATE_STORAGE)
        path.mkdir(exist_ok=True)
        if not path.is_dir():
            raise OperationError(Issue.STATE_STORAGE)
    except OSError as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def resolve_state_directory(path: Path) -> Path:
    """Pin a chosen root to its real path before activation and service creation.

    Aliases must not create separate supervisors over the same SQLite state.
    Sensitive descendants still apply their own link and permission checks.
    """
    prepare_directory(path)
    try:
        resolved = path.resolve(strict=True)
        if str(resolved).startswith("\\\\"):
            raise OperationError(Issue.STATE_STORAGE)
        return resolved
    except (OSError, RuntimeError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def create_state_file(path: Path) -> None:
    """Reserve a nonsecret SQLite file or migration copy without replacing a leaf."""
    verify_leaf(path)
    try:
        with path.open("xb"):
            pass
    except OSError as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def require_private_filesystem(path: Path) -> None:
    """Refuse sensitive writes before creating bytes on storage without ACLs."""
    try:
        if not win32api.GetVolumeInformation(str(path.anchor))[3] & 0x8:
            # FILE_PERSISTENT_ACLS, independent of the filesystem's name.
            raise OperationError(Issue.PRIVATE_STORAGE)
    except (OSError, win32api.error) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def prepare_private_directory(path: Path) -> None:
    """Reject remote/reparse storage and restrict newly created application state.

    Only sensitive subdirectories use this policy. Existing external configs
    are inspected through config_files and never silently resecured.
    """
    try:
        if not path.is_absolute() or str(path).startswith("\\\\"):
            raise OperationError(Issue.STATE_STORAGE)
        for parent in (*reversed(path.parents), path):
            if parent.exists():
                attributes = win32api.GetFileAttributes(str(parent))
                if attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise OperationError(Issue.STATE_STORAGE)
        require_private_filesystem(path)
        if not path.exists():
            security_attributes = win32security.SECURITY_ATTRIBUTES()
            security_attributes.SECURITY_DESCRIPTOR = private_descriptor()
            # CreateDirectory applies the DACL at creation, with no permissive gap.
            win32file.CreateDirectory(str(path), security_attributes)
        if not path.is_dir():
            raise OperationError(Issue.STATE_STORAGE)
        # Existing directories are inspected, never silently given new permissions.
        sd = win32security.GetFileSecurity(
            str(path),
            win32security.OWNER_SECURITY_INFORMATION
            | win32security.DACL_SECURITY_INFORMATION,
        )
        if (
            win32security.ConvertSidToStringSid(sd.GetSecurityDescriptorOwner())
            != user_sid()
        ):
            raise OperationError(Issue.STATE_STORAGE)
        acl = sd.GetSecurityDescriptorDacl()
        allowed = {user_sid(), "S-1-5-18"}
        if acl is None:
            raise OperationError(Issue.STATE_STORAGE)
        for index in range(acl.GetAceCount()):
            header, _mask, sid = acl.GetAce(index)
            if header[0] != win32security.ACCESS_ALLOWED_ACE_TYPE:
                raise OperationError(Issue.STATE_STORAGE)
            if win32security.ConvertSidToStringSid(sid) not in allowed:
                raise OperationError(Issue.STATE_STORAGE)
    except (OSError, win32api.error) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def verify_leaf(path: Path) -> None:
    """Inspect storage leaves without following links; only absence is allowed.

    This is a read-only precheck, not a namespace lock. Sensitive file adapters
    retain their own held-handle checks; external configuration links use their
    separate, explicitly supported inspection policy.
    """
    for suffix in ("", "-wal", "-shm", "-journal"):
        leaf = Path(str(path) + suffix)
        try:
            observation = leaf.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        if (
            not stat.S_ISREG(observation.st_mode)
            or observation.st_file_attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT
            or observation.st_nlink != 1
        ):
            raise OperationError(Issue.STATE_STORAGE)


def _storage_exists(path: Path) -> bool:
    """Only missing storage permits a new root; unreadable storage fails closed."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc
    return True
