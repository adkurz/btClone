"""Memory-only storage locations for conservative transfer collision checks."""

import hashlib
import ipaddress
import json
import posixpath
import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from btclone.domain.models import Issue, OperationError


def overlap(first: str, second: str) -> bool:
    def canonical(value: str) -> str:
        result = posixpath.normpath(value.replace("\\", "/")).rstrip("/").casefold()
        return "" if result == "." else result

    a, b = canonical(first), canonical(second)
    if not a or not b:
        return True
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


@dataclass(frozen=True)
class StoragePath:
    """Opaque settings never establish disjointness merely by being different.

    Known namespaces use effective backend paths. Unknown backend semantics can
    compare paths only with identical settings; otherwise collision is possible.
    Neither namespace fingerprints nor URL paths are persisted or sent to the UI.
    """

    backend: str
    namespace: str = field(repr=False)
    path: str = field(repr=False)
    known: bool = True

    def conflicts(self, other: StoragePath) -> bool:
        if self.backend != other.backend:
            return False
        if self.namespace == other.namespace:
            return overlap(self.path, other.path)
        return not (self.known and other.known)


@dataclass(frozen=True)
class TransferAccess:
    """Resolved roots of one job. Unknown targets require exclusive execution."""

    reads: tuple[StoragePath, ...] = ()
    writes: tuple[StoragePath, ...] = ()
    uncertain: bool = True

    def conflicts(self, other: TransferAccess) -> bool:
        if self.uncertain or other.uncertain:
            return True
        return any(
            a.conflicts(b) for a in self.writes for b in (*other.reads, *other.writes)
        ) or any(a.conflicts(b) for a in self.reads for b in other.writes)


def remote_path(fields: dict[str, str], suffix: str) -> StoragePath:
    """Resolve understood WebDAV URL roots; refuse ambiguous URL spellings.

    Rclone 1.75.2 appends directory roots to the configured WebDAV URL. Decode
    that URL once, independently of the literal (not URL-encoded) remote path.
    A host's different ports, schemes or credentials do not prove distinct data.
    Server-side redirects, aliases and mounts cannot be inferred from settings.
    """
    backend = fields["type"]
    if backend != "webdav":
        fingerprint = hashlib.sha256(
            json.dumps(fields, sort_keys=True).encode()
        ).hexdigest()
        return StoragePath(backend, fingerprint, suffix, known=False)
    try:
        value = fields.get("url", "")
        parts = urlsplit(value)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or any(c.isspace() or ord(c) < 32 for c in value)
            or re.search(r"%(?![0-9a-fA-F]{2})", parts.path)
        ):
            raise ValueError("Ambiguous WebDAV location")
        # Accessing port validates syntax/range even though it is not identity.
        _ = parts.port
        host = parts.hostname.rstrip(".").encode("idna").decode("ascii").casefold()
        if ":" in host:
            host = ipaddress.IPv6Address(host).compressed
        root = unquote(parts.path, errors="strict")
        if not host or any(c in root for c in "%\\") or any(ord(c) < 32 for c in root):
            raise ValueError("Ambiguous WebDAV path")
    except (ValueError, UnicodeError) as exc:
        raise OperationError(Issue.TRANSFER_INPUT) from exc
    if fields.get("unix_socket"):
        # A socket can override any apparent host; reserve the whole backend.
        return StoragePath(backend, "", "", known=False)
    if (
        fields.get("encoding", "") not in {"", "0", "None"}
        or fields.get("vendor") == "sharepoint-ntlm"
    ):
        # Unknown filename transformations must not imply lexical separation.
        suffix = ""
    path = posixpath.join("/" + root.strip("/"), suffix.lstrip("/"))
    return StoragePath(backend, host, path)
