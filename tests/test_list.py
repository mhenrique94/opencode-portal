import json
import time
import unittest
from unittest import mock

from cli_base import PortalCliTestCase, closed_base, server_base
from mock_server import (
    FIXTURE_HOSTNAME,
    FIXTURE_TOKEN,
    FIXTURE_VERSION,
)


class ListTest(PortalCliTestCase):
    def test_json_reports_online_instance(self):
        server = self.start()
        base = server_base(server)
        self.add_instance("desktop", base, token=FIXTURE_TOKEN)

        code, out, err = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["instances"]), 1)
        item = payload["instances"][0]
        self.assertEqual(item["alias"], "desktop")
        self.assertEqual(item["url"], base)
        self.assertEqual(item["hostname"], FIXTURE_HOSTNAME)
        self.assertEqual(item["version"], FIXTURE_VERSION)
        self.assertEqual(item["status"], "online")
        self.assertNotIn("error", item)
        self.assertNotIn(FIXTURE_TOKEN, out + err)
        self.assertIn(("GET", "/api/info"), server.requests)

    def test_text_reports_alias_host_version_status_and_url(self):
        server = self.start()
        base = server_base(server)
        self.add_instance("desktop", base, token=FIXTURE_TOKEN)

        code, out, err = self.run_cli(["list"])

        self.assertEqual(code, 0)
        for expected in ("desktop", "online", FIXTURE_HOSTNAME, FIXTURE_VERSION, base):
            self.assertIn(expected, out)
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_missing_token_is_auth(self):
        server = self.start()
        self.add_instance("desktop", server_base(server))

        code, out, _ = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        item = json.loads(out)["instances"][0]
        self.assertEqual(item["status"], "auth")
        self.assertIn("token", item["error"])
        self.assertEqual(server.requests, [])

    def test_wrong_token_is_auth(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token="token-errado")

        code, out, _ = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        item = json.loads(out)["instances"][0]
        self.assertEqual(item["status"], "auth")
        self.assertIn("pareamento", item["error"])
        self.assertIn(("GET", "/api/info"), server.requests)

    def test_slow_instance_is_offline_within_deadline(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)

        def slow(handler, body):
            time.sleep(0.5)
            return 200, {"hostname": "lento", "version": "1"}

        server.add_route("GET", "/api/info", slow)

        with mock.patch.object(self.portal, "LIST_TOTAL_TIMEOUT", 0.1):
            code, out, _ = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        item = json.loads(out)["instances"][0]
        self.assertEqual(item["status"], "offline")
        self.assertIn("timeout", item["error"])

    def test_info_request_uses_four_second_timeout(self):
        seen = {}

        def fake_get(path, **kwargs):
            seen["path"] = path
            seen["timeout"] = kwargs["timeout"]
            return 200, b'{"hostname": "mock-host", "version": "2.5.1"}'

        with mock.patch.object(self.portal, "http_get", side_effect=fake_get):
            info = self.portal._request_info(
                "http://127.0.0.1:1", "desktop", token=FIXTURE_TOKEN
            )

        self.assertEqual(seen["path"], "/api/info")
        self.assertEqual(seen["timeout"], 4)
        self.assertEqual(info["hostname"], "mock-host")

    def test_closed_port_is_offline_and_exit_is_zero(self):
        self.add_instance("desktop", closed_base(), token=FIXTURE_TOKEN)

        code, out, _ = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        item = json.loads(out)["instances"][0]
        self.assertEqual(item["status"], "offline")
        self.assertIn("error", item)

    def test_offline_instance_does_not_hide_online(self):
        server = self.start()
        self.add_instance("offline", closed_base(), token=FIXTURE_TOKEN)
        self.add_instance("online", server_base(server), token=FIXTURE_TOKEN)

        code, out, _ = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        by_alias = {item["alias"]: item for item in json.loads(out)["instances"]}
        self.assertEqual(by_alias["offline"]["status"], "offline")
        self.assertEqual(by_alias["online"]["status"], "online")

    def test_empty_registry_is_ok(self):
        code, out, err = self.run_cli(["list", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "instances": []})
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_empty_registry_text_mentions_pair(self):
        code, out, _ = self.run_cli(["list"])

        self.assertEqual(code, 0)
        self.assertIn("nenhuma", out)
        self.assertIn("pair", out)

    def test_invalid_registry_exits_2_with_json_error(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / "instances.json"
        path.write_bytes(b"{nao-e-json")
        path.chmod(0o600)

        code, out, _ = self.run_cli(["list", "--json"])

        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["kind"], "invalid_state")


if __name__ == "__main__":
    unittest.main()
