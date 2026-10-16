"""Decode stored rclone passwords for native protected editing in memory only."""

import base64
import re

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# Public rclone obscure format key, not a config-unlock or user credential.
# https://github.com/rclone/rclone/blob/v1.75.2/fs/config/obscure/obscure.go
_OBSCURE_KEY = bytes.fromhex(
    "9c935b48730a554d6bfd7c63c886a92bd390198eb8128afbf4de162b8b95f638"
)


def password_value(value: str) -> str | None:
    """Return the original value for a native password control, or unknown.

    Decode in the worker; callers must keep the result in protected inputs and
    exclude it from repr, diagnostics, persistence and ordinary UI text.
    Never guess a plaintext fallback or expose decoding failures/secret values.
    This is unrelated to config encryption and never accesses the secret store.
    """
    if not value:
        return ""
    if len(value) > 524288 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        return None
    try:
        encoded = base64.b64decode(
            value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
        )
        if (
            len(encoded) < 16
            or base64.urlsafe_b64encode(encoded).rstrip(b"=").decode("ascii") != value
        ):
            return None
        decoder = Cipher(
            algorithms.AES(_OBSCURE_KEY), modes.CTR(encoded[:16])
        ).decryptor()
        clear = (decoder.update(encoded[16:]) + decoder.finalize()).decode("utf-8")
        return (
            clear
            if len(clear) <= 65536 and not any(c in clear for c in "\0\r\n")
            else None
        )
    except ValueError, UnicodeError:
        return None
