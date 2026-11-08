"""Public SSH key evidence, bound to the reviewed remote revision."""

import base64
import hashlib
from dataclasses import dataclass

from cryptography.hazmat.primitives.serialization import load_ssh_public_key

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Remote


def fingerprint(public_key: str) -> str:
    """Validate a plain public key and return its OpenSSH SHA256 fingerprint."""
    try:
        if len(public_key) > 16384 or any(ord(c) < 32 for c in public_key):
            raise ValueError("Invalid public key")
        algorithm, encoded = public_key.split(" ")
        if algorithm not in {
            "ssh-rsa",
            "ssh-ed25519",
            "ecdsa-sha2-nistp256",
            "ecdsa-sha2-nistp384",
            "ecdsa-sha2-nistp521",
        }:
            raise ValueError("Unsupported public key")
        data = base64.b64decode(encoded, validate=True)
        load_ssh_public_key(public_key.encode("ascii"))
        return "SHA256:" + base64.b64encode(hashlib.sha256(data).digest()).decode(
            "ascii"
        ).rstrip("=")
    except (ValueError, TypeError, UnicodeError) as exc:
        raise OperationError(Issue.REMOTE_INPUT) from exc


@dataclass(frozen=True)
class HostKeyOffer:
    """Memory-only public evidence; accepting it replaces this remote's trust policy."""

    remote: Remote
    host: str
    port: int
    public_key: str
    previous_fingerprints: tuple[str, ...]
    known_hosts_file: str
    expires_at: float

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.public_key)
