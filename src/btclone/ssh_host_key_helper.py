"""No-GUI SSH handshake, isolated so DNS and protocol work have a hard deadline.

Never authenticate, load user keys, consult an agent or send backend credentials.
The owning process bounds runtime/output and terminates this owned process tree.
"""

import asyncio
import logging
import sys
from typing import TYPE_CHECKING

import pywintypes
import win32api
import win32file

if TYPE_CHECKING:
    from asyncssh import SSHKey


async def _get_host_key(host: str, port: int) -> SSHKey | None:
    import asyncssh

    try:
        # AsyncSSH prepares connection options before it stops at key exchange.
        # Disable the default lookups during that preparation as well.
        options = asyncssh.SSHClientConnectionOptions(
            config=None,
            known_hosts=None,
            x509_trusted_certs=None,
            x509_trusted_cert_paths=None,
            client_keys=None,
            agent_path=None,
            connect_timeout=9,
        )
        return await asyncssh.get_server_host_key(
            host,
            port,
            config=None,
            server_host_key_algs=(
                "ssh-ed25519",
                "ecdsa-sha2-nistp256",
                "ecdsa-sha2-nistp384",
                "ecdsa-sha2-nistp521",
                "rsa-sha2-512",
                "rsa-sha2-256",
            ),
            options=options,
        )
    except asyncssh.Error:
        return None


def main(arguments: list[str] | None = None) -> int:
    """Write only the negotiated public key; discard untrusted protocol errors."""
    logging.disable(logging.CRITICAL)
    try:
        values = arguments if arguments is not None else sys.argv[1:]
        if len(values) != 2:
            return 1
        host, raw_port = values
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        port = int(raw_port)
        if not host or not 1 <= port <= 65535:
            return 1
        key = asyncio.run(_get_host_key(host, port))
        if key is None:
            return 1
        output = b" ".join(key.export_public_key().split(maxsplit=2)[:2])
        if len(output) > 16384:
            return 1
        # A windowed PyInstaller executable has no Python sys.stdout.
        win32file.WriteFile(win32api.GetStdHandle(-11), output)
        return 0
    except OSError, EOFError, ValueError, pywintypes.error:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
