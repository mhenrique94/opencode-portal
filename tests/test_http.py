import base64
import json
import unittest
import urllib.error
import urllib.request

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


if __name__ == "__main__":
    unittest.main()
