"""No-GUI SSH handshake, isolated so DNS and protocol work have a hard deadline.

Never authenticate, load user keys, consult an agent or send backend credentials.
The owning process bounds runtime/output and terminates this owned process tree.
"""

import logging
import socket
import sys

import paramiko
import pywintypes
import win32api
import win32file


def main(arguments: list[str] | None = None) -> int:
    """Write only the negotiated public key; discard untrusted protocol errors."""
    logging.disable(logging.CRITICAL)
    try:
        values = arguments if arguments is not None else sys.argv[1:]
        if len(values) != 2:
            return 1
        host, port = values
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        with (
            socket.create_connection((host, int(port)), timeout=4) as sock,
            paramiko.Transport(sock) as transport,
        ):
            transport.banner_timeout = 4
            transport.handshake_timeout = 4
            transport.start_client(timeout=5)
            key = transport.get_remote_server_key()
            output = f"{key.get_name()} {key.get_base64()}".encode("ascii")
            if len(output) > 16384:
                return 1
            # A windowed PyInstaller executable has no Python sys.stdout.
            win32file.WriteFile(win32api.GetStdHandle(-11), output)
        return 0
    except OSError, EOFError, ValueError, paramiko.SSHException, pywintypes.error:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
