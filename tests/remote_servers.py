"""Disposable loopback protocol servers. No production endpoint or test shortcuts."""

import base64
import contextlib
import json
import logging
import socket
import ssl
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path

import paramiko
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.ioloop import IOLoop
from pyftpdlib.servers import FTPServer

from btclone.infrastructure.config_files import write_private

USER, PASSWORD = "remote-fixture", "Backend-password-ä!"


def oauth_token(**changes):
    """Build a disposable rclone token for external config-edit fixtures."""
    return json.dumps(
        {
            "access_token": "access-canary",
            "refresh_token": "grant-canary",
            "expiry": "2026-10-20T20:00:00+00:00",
            "token_type": "Bearer",
            **changes,
        }
    )


@contextlib.contextmanager
def webdav(
    tls_directory: Path | None = None,
    *,
    failure: tuple[int, bytes] | None = None,
    unauthorized_reason: str | None = None,
):
    class Handler(BaseHTTPRequestHandler):
        def do_PROPFIND(self):
            expected = (
                "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
            )
            if self.headers.get("Authorization") != expected:
                self.send_response(401, unauthorized_reason)
                self.send_header("WWW-Authenticate", 'Basic realm="fixture"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if failure is not None:
                status, body = failure
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = b"""<?xml version="1.0" encoding="utf-8"?>
<d:multistatus xmlns:d="DAV:"><d:response><d:href>/</d:href><d:propstat><d:prop>
<d:resourcetype><d:collection/></d:resourcetype><d:getlastmodified>Tue, 13 Oct 2026 12:00:00 GMT</d:getlastmodified>
</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response></d:multistatus>"""
            self.send_response(207)
            self.send_header("Content-Type", "application/xml")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if tls_directory is not None:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(UTC) - timedelta(minutes=5))
            .not_valid_after(datetime.now(UTC) + timedelta(hours=1))
            .add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),
                critical=False,
            )
            .sign(key, hashes.SHA256())
        )
        cert_path, key_path = (
            tls_directory / "fixture-cert.pem",
            tls_directory / "fixture-key.pem",
        )
        write_private(cert_path, certificate.public_bytes(serialization.Encoding.PEM))
        write_private(
            key_path,
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_path, key_path)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "url": f"{'https' if tls_directory else 'http'}://127.0.0.1:{server.server_port}/",
            "vendor": "other",
            "user": USER,
            "pass": PASSWORD,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)
        assert not thread.is_alive()


@contextlib.contextmanager
def ftp(root: Path):
    authorizer = DummyAuthorizer()
    authorizer.add_user(USER, PASSWORD, str(root), perm="elr")

    class Handler(FTPHandler):
        auth_failed_timeout = 0

    Handler.authorizer = authorizer
    loop = IOLoop()
    server = FTPServer(("127.0.0.1", 0), Handler, ioloop=loop)
    port = server.socket.getsockname()[1]
    thread = threading.Thread(
        target=lambda: server.serve_forever(timeout=0.02, handle_exit=False),
        daemon=True,
    )
    thread.start()
    try:
        yield {
            "host": "127.0.0.1",
            "port": str(port),
            "user": USER,
            "pass": PASSWORD,
            "encoding": "None",
        }
    finally:
        server.close_all()
        loop.close()
        thread.join(3)
        assert not thread.is_alive()


@contextlib.contextmanager
def sftp(
    root: Path, *, key_auth=False, contacted=None, host_keys=None, authenticated=None
):
    logging.getLogger("paramiko.transport").setLevel(logging.CRITICAL)
    host_keys = host_keys if host_keys is not None else [paramiko.RSAKey.generate(2048)]
    host_key = host_keys[0]
    user_key = paramiko.RSAKey.generate(2048)
    key_path = root / "client-key.pem"
    user_key.write_private_key_file(str(key_path))
    server_socket = socket.socket()
    server_socket.bind(("127.0.0.1", 0))
    server_socket.listen(8)
    server_socket.settimeout(0.1)
    port = server_socket.getsockname()[1]
    known = root / "known_hosts"
    known.write_text(
        f"[127.0.0.1]:{port} {host_key.get_name()} {host_key.get_base64()}\n",
        encoding="ascii",
    )
    content = root / "server-content"
    content.mkdir()

    class Authentication(paramiko.ServerInterface):
        def check_auth_none(self, username):
            if authenticated is not None:
                authenticated.set()
            return paramiko.AUTH_FAILED

        def get_allowed_auths(self, username):
            return "publickey" if key_auth else "password"

        def check_auth_password(self, username, password):
            if authenticated is not None:
                authenticated.set()
            return (
                paramiko.AUTH_SUCCESSFUL
                if not key_auth and username == USER and password == PASSWORD
                else paramiko.AUTH_FAILED
            )

        def check_auth_publickey(self, username, key):
            return (
                paramiko.AUTH_SUCCESSFUL
                if key_auth and username == USER and key == user_key
                else paramiko.AUTH_FAILED
            )

        def check_channel_request(self, kind, channel_id):
            return (
                paramiko.OPEN_SUCCEEDED
                if kind == "session"
                else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
            )

    class Files(paramiko.SFTPServerInterface):
        def path(self, remote):
            path = (content / remote.lstrip("/")).resolve()
            return path if path.is_relative_to(content) else None

        def stat(self, remote):
            path = self.path(remote)
            return (
                paramiko.SFTPAttributes.from_stat(path.stat())
                if path and path.exists()
                else paramiko.SFTP_NO_SUCH_FILE
            )

        lstat = stat

        def list_folder(self, remote):
            path = self.path(remote)
            if path is None or not path.is_dir():
                return paramiko.SFTP_NO_SUCH_FILE
            result = []
            for entry in path.iterdir():
                attr = paramiko.SFTPAttributes.from_stat(entry.stat())
                attr.filename = entry.name
                result.append(attr)
            return result

    stopped = threading.Event()
    transports = []
    workers = []

    def serve(client):
        transport = paramiko.Transport(client)
        transports.append(transport)
        try:
            transport.add_server_key(host_keys[0])
            transport.set_subsystem_handler("sftp", paramiko.SFTPServer, Files)
            transport.start_server(server=Authentication())
            while transport.is_active() and not stopped.wait(0.02):
                pass
        except paramiko.SSHException, EOFError, OSError:
            # Invalid credentials/host-key disconnects are intentional scenarios.
            pass
        finally:
            transport.close()

    def accept():
        while not stopped.is_set():
            try:
                client, _ = server_socket.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            if contacted is not None:
                contacted.set()
            worker = threading.Thread(target=serve, args=(client,), daemon=True)
            workers.append(worker)
            worker.start()

    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    try:
        fields = {
            "host": "127.0.0.1",
            "port": str(port),
            "user": USER,
            "known_hosts_file": str(known),
            "disable_hashcheck": "true",
        }
        fields.update({"key_file": str(key_path)} if key_auth else {"pass": PASSWORD})
        yield fields, known
    finally:
        stopped.set()
        server_socket.close()
        thread.join(3)
        for transport in transports:
            transport.close()
        for worker in workers:
            worker.join(3)
            assert not worker.is_alive()
        assert not thread.is_alive()
