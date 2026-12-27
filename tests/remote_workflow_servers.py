"""Test-only writable WebDAV and OAuth endpoints; no cloud account access."""

import base64
import contextlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit
from xml.sax.saxutils import escape

USER, PASSWORD = "remote-test", "Disposable-backend-password!"


@contextlib.contextmanager
def server(handler):
    http = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    http.daemon_threads = True
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}"
    finally:
        http.shutdown()
        http.server_close()
        thread.join(3)
        assert not thread.is_alive()


class ListingPause:
    """Keep PROPFIND unanswered until the test has observed client teardown."""

    def __init__(self) -> None:
        self.enabled = threading.Event()
        self.entered = threading.Event()
        self.release = threading.Event()


@contextlib.contextmanager
def writable_webdav(
    root: Path,
    *,
    response_status=None,
    response_body=b"",
    put_started=None,
    pause: ListingPause | None = None,
):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body=b"", headers=None):
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def local_path(self):
            if response_status is not None and (status := response_status()):
                self.reply(status, response_body)
                return None
            auth = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
            if self.headers.get("Authorization") != auth:
                self.reply(401, headers={"WWW-Authenticate": 'Basic realm="test"'})
                return None
            path = root / unquote(urlsplit(self.path).path).lstrip("/")
            if not path.resolve().is_relative_to(root.resolve()):
                self.reply(403)
                return None
            return path

        def do_MKCOL(self):
            if (path := self.local_path()) is not None:
                path.mkdir(parents=True, exist_ok=True)
                self.reply(201)

        def do_PUT(self):
            if (path := self.local_path()) is not None:
                size = int(self.headers.get("Content-Length", "0"))
                assert size <= 1024 * 1024
                if put_started is not None:
                    put_started.set()
                data = self.rfile.read(size)
                if len(data) != size:
                    return
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                self.reply(201)

        def do_GET(self):
            if (path := self.local_path()) is not None:
                self.reply(200, path.read_bytes()) if path.is_file() else self.reply(
                    404
                )

        do_HEAD = do_GET

        def do_PROPFIND(self):
            if (path := self.local_path()) is None:
                return
            if pause is not None and pause.enabled.is_set():
                pause.entered.set()
                pause.release.wait(8)
                return
            if not path.exists():
                self.reply(404)
                return
            items = [path]
            if path.is_dir() and self.headers.get("Depth") != "0":
                items.extend(path.iterdir())
            parts = []
            for item in items:
                href = "/" + quote(item.relative_to(root).as_posix().rstrip("."))
                if item.is_dir():
                    href += "/" if not href.endswith("/") else ""
                parts.append(
                    f"<d:response><d:href>{escape(href)}</d:href><d:propstat><d:prop>"
                    f"<d:resourcetype>{'<d:collection/>' if item.is_dir() else ''}</d:resourcetype>"
                    f"<d:getcontentlength>{item.stat().st_size if item.is_file() else 0}</d:getcontentlength>"
                    "<d:getlastmodified>Wed, 14 Oct 2026 12:00:00 GMT</d:getlastmodified>"
                    "<d:getcontenttype>application/octet-stream</d:getcontenttype>"
                    "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
                )
            body = (
                '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
                + "".join(parts)
                + "</d:multistatus>"
            ).encode()
            self.reply(207, body, {"Content-Type": "application/xml"})

    with server(Handler) as url:
        yield {"url": url + "/", "vendor": "other", "user": USER, "pass": PASSWORD}


def oauth_expiry_trigger(monkeypatch) -> threading.Event:
    """Advance only the job clock once its real loopback URL is visible."""
    from btclone.infrastructure import oauth_jobs

    expiry = threading.Event()

    def monotonic():
        advance = 600 if expiry.is_set() else 0
        return time.monotonic() + advance

    monkeypatch.setattr(oauth_jobs, "time", SimpleNamespace(monotonic=monotonic))
    return expiry


@contextlib.contextmanager
def oauth_endpoint():
    exchanged = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            query = parse_qs(urlsplit(self.path).query)
            callback = (
                query["redirect_uri"][0]
                + "?"
                + urlencode(
                    {"state": query["state"][0], "code": "fixture-authorization-code"}
                )
            )
            self.send_response(302)
            self.send_header("Location", callback)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            values = parse_qs(
                self.rfile.read(int(self.headers["Content-Length"])).decode()
            )
            assert values.get("code") == ["fixture-authorization-code"] or values.get(
                "grant_type"
            ) == ["refresh_token"]
            exchanged.append(values)
            token = json.dumps(
                {
                    "access_token": "fixture-access-token",
                    "refresh_token": "fixture-refresh-token",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(token)))
            self.end_headers()
            self.wfile.write(token)

    with server(Handler) as url:
        yield url, exchanged
