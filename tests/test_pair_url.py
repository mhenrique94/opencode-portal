import json
import stat
import unittest
from unittest import mock

from cli_base import PortalCliTestCase, closed_base, server_base
from mock_server import (
    FIXTURE_HOSTNAME,
    FIXTURE_TOKEN,
    FIXTURE_VERSION,
)


class PairUrlTest(PortalCliTestCase):
    def test_valid_token_is_validated_before_storing(self):
        server = self.start()
        base = server_base(server)

        code, out, err = self.run_cli(
            ["pair", "desktop", "--url", base, "--json"], FIXTURE_TOKEN + "\n"
        )

        self.assertEqual(code, 0)
        entry = self.portal.registry_load()["desktop"]
        self.assertEqual(entry["url"], base)
        self.assertEqual(entry["hostname"], FIXTURE_HOSTNAME)
        self.assertEqual(entry["version"], FIXTURE_VERSION)
        path = self.token_path()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(path.read_text(encoding="utf-8").strip(), FIXTURE_TOKEN)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["url"], base)
        self.assertNotIn("token", payload)
        self.assertNotIn(FIXTURE_TOKEN, out + err)
        self.assertIn(("GET", "/api/info"), server.requests)

    def test_invalid_token_does_not_create_alias(self):
        server = self.start()

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", server_base(server), "--json"],
            "token-errado\n",
        )

        self.assertEqual(code, 3)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["kind"], "unauthorized")
        self.assertEqual(payload["error"]["status"], 401)
        self.assertFalse((self.data_dir / "instances.json").exists())
        self.assertFalse(self.token_path().exists())

    def test_existing_alias_preserves_url_and_token_on_401(self):
        old_server = self.start()
        new_server = self.start()
        old_base = server_base(old_server)
        self.add_instance("desktop", old_base, token=FIXTURE_TOKEN)

        code, _, _ = self.run_cli(
            ["pair", "desktop", "--url", server_base(new_server), "--json"],
            "token-errado\n",
        )

        self.assertEqual(code, 3)
        registry = self.portal.registry_load()
        self.assertEqual(registry["desktop"]["url"], old_base)
        self.assertEqual(self.portal.token_read("desktop"), FIXTURE_TOKEN)

    def test_existing_alias_preserves_on_network_failure(self):
        server = self.start()
        old_base = server_base(server)
        self.add_instance("desktop", old_base, token=FIXTURE_TOKEN)

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", closed_base(), "--json"], "novo-token\n"
        )

        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["error"]["kind"], "offline")
        registry = self.portal.registry_load()
        self.assertEqual(registry["desktop"]["url"], old_base)
        self.assertEqual(self.portal.token_read("desktop"), FIXTURE_TOKEN)

    def test_public_http_is_invalid_url(self):
        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", "http://example.com", "--json"],
            FIXTURE_TOKEN,
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_url")
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_private_http_warns_on_stderr(self):
        server = self.start()
        base = server_base(server)

        code, _, err = self.run_cli(
            ["pair", "desktop", "--url", base], FIXTURE_TOKEN + "\n"
        )

        self.assertEqual(code, 0)
        self.assertIn("aviso", err)
        self.assertIn("http://", err)

    def test_url_is_normalized_without_trailing_slash(self):
        server = self.start()
        base = server_base(server)

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", base + "/", "--json"], FIXTURE_TOKEN
        )

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["url"], base)
        self.assertEqual(self.portal.registry_load()["desktop"]["url"], base)

    def test_multiline_token_is_invalid_usage(self):
        server = self.start()

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", server_base(server), "--json"],
            "linha1\nlinha2\n",
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_invalid_registry_does_not_validate_or_store(self):
        server = self.start()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        registry = self.data_dir / "instances.json"
        registry.write_bytes(b"{corrompido")
        registry.chmod(0o600)

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", server_base(server), "--json"],
            FIXTURE_TOKEN,
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_state")
        self.assertEqual(server.requests, [])
        self.assertEqual(registry.read_bytes(), b"{corrompido")
        self.assertFalse(self.token_path().exists())

    def test_io_failure_returns_internal_error(self):
        server = self.start()

        with mock.patch("os.replace", side_effect=OSError("falha simulada")):
            code, out, err = self.run_cli(
                ["pair", "desktop", "--url", server_base(server), "--json"],
                FIXTURE_TOKEN,
            )

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "internal_error")
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
