import base64
import json
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from helpers import load_portal
from mock_server import (
    FIXTURE_HOSTNAME,
    FIXTURE_TOKEN,
    FIXTURE_VERSION,
    start_server,
)


def auth_header(token=FIXTURE_TOKEN):
    raw = f"opencode:{token}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def request(base, path, token=None):
    headers = {"Authorization": auth_header(token)} if token is not None else {}
    return urllib.request.Request(base + path, headers=headers)


class MockServerTest(unittest.TestCase):
    def test_info_requires_auth_and_stops_server(self):
        with start_server() as server:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(base + "/api/info", timeout=5)
            self.assertEqual(ctx.exception.code, 401)
            ctx.exception.close()

            with urllib.request.urlopen(
                request(base, "/api/info", FIXTURE_TOKEN), timeout=5
            ) as response:
                self.assertEqual(response.status, 200)
                payload = json.loads(response.read())

            self.assertEqual(payload["version"], FIXTURE_VERSION)
            self.assertEqual(payload["hostname"], FIXTURE_HOSTNAME)
            self.assertTrue(server.thread.is_alive())
            self.assertEqual(server.requests[-1][:2], ("GET", "/api/info"))

        self.assertFalse(server.thread.is_alive())

    def test_connect_route_skips_auth(self):
        with start_server() as server:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with urllib.request.urlopen(
                base + "/auth/connect/code123", timeout=5
            ) as response:
                self.assertEqual(response.status, 200)
                payload = json.loads(response.read())

            self.assertEqual(payload["token"], FIXTURE_TOKEN)
            self.assertEqual(payload["code"], "code123")
            self.assertEqual(
                server.requests[-1][:2], ("GET", "/auth/connect/code123")
            )

    def test_wrong_token_is_unauthorized(self):
        with start_server() as server:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(
                    request(base, "/api/info", "token-errado"), timeout=5
                )
            self.assertEqual(ctx.exception.code, 401)
            ctx.exception.close()

    def test_unknown_route_with_auth_is_not_found(self):
        with start_server() as server:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(
                    request(base, "/api/desconhecida", FIXTURE_TOKEN), timeout=5
                )
            self.assertEqual(ctx.exception.code, 404)
            ctx.exception.close()

    def test_request_log_does_not_store_auth_header(self):
        with start_server() as server:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with urllib.request.urlopen(
                request(base, "/api/info", FIXTURE_TOKEN), timeout=5
            ) as response:
                response.read()
            self.assertTrue(server.requests)
            for entry in server.requests:
                self.assertEqual(len(entry), 2)


class HttpClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.env = mock.patch.dict(
            os.environ, {"HOME": str(self.home), "OPENCODE_SESSION_ID": "chat-1"}
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.alias = "desktop"

    def start(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        server = stack.enter_context(start_server())
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        return server

    def token(self, value=FIXTURE_TOKEN):
        self.portal.token_write(self.alias, value)

    def request_kwargs(self, timeout=5):
        return {
            "base_url": self.base,
            "alias": self.alias,
            "timeout": timeout,
        }

    def test_get_info_with_basic_auth(self):
        server = self.start()
        self.token()

        status, body = self.portal.http_get(
            "/api/info", **self.request_kwargs()
        )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["hostname"], FIXTURE_HOSTNAME)
        self.assertEqual(server.requests[-1], ("GET", "/api/info"))

    def test_post_json_sends_json_body(self):
        server = self.start()
        self.token()

        def echo(handler, body):
            return 200, {
                "received": json.loads(body),
                "contentType": handler.headers.get("Content-Type"),
            }

        server.add_route("POST", "/api/echo", echo)

        status, body = self.portal.http_post_json(
            "/api/echo", {"texto": "olá"}, **self.request_kwargs()
        )

        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["received"], {"texto": "olá"})
        self.assertEqual(payload["contentType"], "application/json")

    def test_error_status_and_body_are_preserved(self):
        self.start()
        self.token("token-errado")

        status, body = self.portal.http_get(
            "/api/info", **self.request_kwargs()
        )

        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["message"], "unauthorized")

    def test_non_json_response_raises_remote_error(self):
        server = self.start()
        self.token()
        server.add_raw_route("GET", "/proxy", 200, b"<html>tunel</html>")

        status, body = self.portal.http_get("/proxy", **self.request_kwargs())

        self.assertEqual(status, 200)
        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.decode_json_response(status, body)
        self.assertEqual(ctx.exception.kind, "remote_error")
        self.assertEqual(ctx.exception.status, 200)
        self.assertIn("não-JSON", ctx.exception.message)

    def test_redirect_does_not_forward_authorization(self):
        server = self.start()
        self.token()
        with start_server() as target:
            target_base = f"http://127.0.0.1:{target.server_address[1]}"
            server.add_raw_route(
                "GET",
                "/api/info",
                302,
                b"",
                headers={"Location": target_base + "/api/info"},
            )
            status, body = self.portal.http_get(
                "/api/info", **self.request_kwargs()
            )

        self.assertEqual(status, 302)
        self.assertEqual(body, b"")
        self.assertEqual(target.requests, [])

    def test_timeout_is_propagated(self):
        server = self.start()
        self.token()

        def slow(handler, body):
            time.sleep(0.5)
            return 200, {}

        server.add_route("GET", "/api/slow", slow)

        with self.assertRaises(TimeoutError):
            self.portal.http_get(
                "/api/slow", **self.request_kwargs(timeout=0.05)
            )

    def test_token_never_appears_in_output_or_exception(self):
        server = self.start()
        self.token()

        stdout = StringIO()
        stderr = StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status, body = self.portal.http_get(
                "/api/info", **self.request_kwargs()
            )
            self.assertEqual(status, 200)
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.decode_json_response(500, b"<html>erro</html>")

        combined = stdout.getvalue() + stderr.getvalue() + str(ctx.exception)
        self.assertNotIn(FIXTURE_TOKEN, combined)
        self.assertNotIn(FIXTURE_TOKEN, body.decode("utf-8"))
        for method, path in server.requests:
            self.assertNotIn(FIXTURE_TOKEN, method)
            self.assertNotIn(FIXTURE_TOKEN, path)

    def test_empty_success_body_decodes_to_none(self):
        self.assertIsNone(self.portal.decode_json_response(204, b""))
        self.assertIsNone(self.portal.decode_json_response(200, b""))

    def test_empty_error_body_is_remote_error(self):
        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.decode_json_response(502, b"")

        self.assertEqual(ctx.exception.kind, "remote_error")
        self.assertEqual(ctx.exception.status, 502)

    def test_missing_token_is_unauthorized_error(self):
        self.start()

        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.http_get("/api/info", **self.request_kwargs())

        self.assertEqual(ctx.exception.kind, "unauthorized")


if __name__ == "__main__":
    unittest.main()
