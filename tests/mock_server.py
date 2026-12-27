"""Servidor HTTP mínimo para os testes de integração do `oc-portal`."""

import base64
import hmac
import json
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

FIXTURE_TOKEN = "fixture-token"
FIXTURE_VERSION = "2.5.1"
FIXTURE_HOSTNAME = "mock-host"


def info_route(handler, body):
    return 200, {
        "version": FIXTURE_VERSION,
        "hostname": FIXTURE_HOSTNAME,
        "urls": [],
    }


class MockPortalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, server_address=("127.0.0.1", 0), token=FIXTURE_TOKEN):
        super().__init__(server_address, MockPortalHandler)
        self.token = token
        self.requests = []
        self.raw_paths = []
        self.routes = {}
        self.raw_routes = {}
        self.lock = threading.Lock()
        self.thread = None
        self.add_route("GET", "/api/info", info_route)

    def add_route(self, method, path, handler):
        self.routes[(method.upper(), path)] = handler

    def add_raw_route(
        self, method, path, status, body, content_type="text/html", headers=None
    ):
        self.raw_routes[(method.upper(), path)] = (
            status,
            body,
            content_type,
            headers or {},
        )

    def record(self, method, path, raw_path):
        with self.lock:
            self.requests.append((method, path))
            self.raw_paths.append(raw_path)

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if isinstance(error, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


class MockPortalHandler(BaseHTTPRequestHandler):
    server_version = "MockPortal/1.0"
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        path = urlsplit(self.path).path
        self.server.record(method, path, self.path)
        if path.startswith("/auth/connect/"):
            code = path.rsplit("/", 1)[-1]
            self._send_json(200, {"token": self.server.token, "code": code})
            return
        if not self._authorized():
            self._send_json(401, {"message": "unauthorized"})
            return
        raw = self.server.raw_routes.get((method, path))
        if raw is not None:
            status, body, content_type, extra_headers = raw
            self._send_raw(status, body, content_type, extra_headers)
            return
        handler = self.server.routes.get((method, path))
        if handler is None:
            self._send_json(404, {"message": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        status, payload = handler(self, body)
        self._send_json(status, payload)

    def _authorized(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            decoded = base64.b64decode(header[6:], validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return False
        user, separator, token = decoded.partition(":")
        return (
            separator == ":"
            and user == "opencode"
            and hmac.compare_digest(token, self.server.token)
        )

    def _send_json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self._send_raw(status, data, "application/json")

    def _send_raw(self, status, data, content_type, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass


@contextmanager
def start_server(token=FIXTURE_TOKEN):
    server = MockPortalServer(token=token)
    thread = threading.Thread(
        target=server.serve_forever, name="mock-portal", daemon=True
    )
    server.thread = thread
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
