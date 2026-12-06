"""Verify the windowed package can retrieve a public key without authentication."""

import argparse
import json
import socket
import subprocess
import threading
from pathlib import Path
from uuid import uuid4

import paramiko

from btclone.domain.ssh_trust import fingerprint
from btclone.infrastructure.ssh_host_key import host_key_probe_environment

ROOT = Path(__file__).resolve().parents[1]


def verify(package: Path) -> Path:
    """Use a disposable loopback SSH server; no configuration or vault is needed."""
    key = paramiko.RSAKey.generate(2048)
    stop = threading.Event()
    errors: list[Exception] = []
    transports: list[paramiko.Transport] = []

    class RejectAuthentication(paramiko.ServerInterface):
        def check_auth_none(self, username):
            errors.append(ValueError("Public-key helper attempted authentication"))
            return paramiko.AUTH_FAILED

        def get_allowed_auths(self, username):
            errors.append(ValueError("Public-key helper attempted authentication"))
            return ""

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(0.1)

        def serve() -> None:
            while not stop.is_set():
                try:
                    client, _ = listener.accept()
                except TimeoutError:
                    continue
                try:
                    with client, paramiko.Transport(client) as transport:
                        transports.append(transport)
                        transport.add_server_key(key)
                        transport.start_server(server=RejectAuthentication())
                        stop.wait(10)
                except (OSError, EOFError, paramiko.SSHException) as exc:
                    errors.append(exc)
                return

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        try:
            result = subprocess.run(
                [
                    str(package / "btClone.exe"),
                    "--ssh-host-key",
                    "127.0.0.1",
                    str(listener.getsockname()[1]),
                ],
                env=host_key_probe_environment(),
                capture_output=True,
                check=True,
                timeout=15,
            )
            actual = fingerprint(result.stdout.decode("ascii"))
            if actual != key.fingerprint or errors:
                raise ValueError("Packaged SSH host-key evidence did not match")
        finally:
            stop.set()
            for transport in transports:
                transport.close()
            worker.join(5)
        if worker.is_alive():
            raise ValueError("Packaged SSH probe server did not stop")
    root = ROOT / "target" / f"ssh-package-{uuid4().hex}"
    root.mkdir()
    evidence = root / "evidence.json"
    evidence.write_text(
        json.dumps(
            {"package": str(package), "fingerprint": actual, "authenticated": False},
            indent=2,
        ),
        encoding="utf-8",
    )
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    print(verify(parser.parse_args().package.absolute()))
