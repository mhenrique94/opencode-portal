import io
import json
import stat
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from cli_base import PortalCliTestCase, closed_base, server_base
from mock_server import (
    FIXTURE_HOSTNAME,
    FIXTURE_TOKEN,
    FIXTURE_VERSION,
)


def connect_link(base, code):
    return f"{base}/auth/connect/{code}"


class PairLinkTest(PortalCliTestCase):
    def allow_loopback_link(self):
        patcher = mock.patch.object(
            self.portal, "_host_is_loopback", return_value=False
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_link_from_stdin_stores_token_and_reports_host(self):
        server = self.start()
        base = server_base(server)
        self.allow_loopback_link()

        code, out, err = self.run_cli(
            ["pair", "desktop"], connect_link(base, "code-1") + "\n"
        )

        self.assertEqual(code, 0)
        entry = self.portal.registry_load()["desktop"]
        self.assertEqual(entry["alias"], "desktop")
        self.assertEqual(entry["url"], base)
        self.assertEqual(entry["token"], "desktop.token")
        self.assertEqual(entry["hostname"], FIXTURE_HOSTNAME)
        self.assertEqual(entry["version"], FIXTURE_VERSION)
        self.assertTrue(entry["pairedAt"])
        path = self.token_path()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(path.read_text(encoding="utf-8").strip(), FIXTURE_TOKEN)
        self.assertIn(base, out)
        self.assertIn(FIXTURE_HOSTNAME, out)
        self.assertIn(FIXTURE_VERSION, out)
        self.assertNotIn(FIXTURE_TOKEN, out + err)
        self.assertIn(("GET", "/auth/connect/code-1"), server.requests)
        self.assertIn(("GET", "/api/info"), server.requests)

    def test_json_output_has_envelope_and_chosen_url(self):
        server = self.start()
        base = server_base(server)
        self.allow_loopback_link()

        code, out, err = self.run_cli(
            ["pair", "desktop", "--json"], connect_link(base, "code-2")
        )

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["alias"], "desktop")
        self.assertEqual(payload["url"], base)
        self.assertEqual(payload["hostname"], FIXTURE_HOSTNAME)
        self.assertEqual(payload["version"], FIXTURE_VERSION)
        self.assertTrue(payload["pairedAt"])
        self.assertNotIn("token", payload)
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_multiple_urls_continue_after_network_failure(self):
        server = self.start()
        first = closed_base()
        second = server_base(server)
        text = "\n".join(
            (connect_link(first, "code-3"), connect_link(second, "code-3"))
        )
        self.allow_loopback_link()

        code, out, _ = self.run_cli(["pair", "desktop", "--json"], text)

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["url"], second)
        self.assertEqual(self.portal.registry_load()["desktop"]["url"], second)
        self.assertIn(("GET", "/auth/connect/code-3"), server.requests)

    def test_stops_after_first_successful_redemption(self):
        first = self.start()
        second = self.start()
        text = " ".join(
            (
                connect_link(server_base(first), "code-4"),
                connect_link(server_base(second), "code-4"),
            )
        )
        self.allow_loopback_link()

        code, out, _ = self.run_cli(["pair", "desktop", "--json"], text)

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["url"], server_base(first))
        self.assertIn(("GET", "/auth/connect/code-4"), first.requests)
        self.assertNotIn(("GET", "/auth/connect/code-4"), second.requests)

    def test_image_input_is_invalid_usage(self):
        code, out, _ = self.run_cli(
            ["pair", "desktop", "--json"], "\x89PNG\r\n\x1a\nconteudo"
        )

        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["kind"], "invalid_usage")
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_binary_png_stdin_is_invalid_usage(self):
        raw = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", stdin), redirect_stdout(stdout), redirect_stderr(stderr):
            code = self.portal.main(["pair", "desktop", "--json"])

        self.assertEqual(code, 2)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["error"]["kind"], "invalid_usage")
        self.assertIn("PNG", payload["error"]["message"])
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_binary_png_stdin_with_surrogateescape_is_invalid_usage(self):
        raw = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        stdin = io.TextIOWrapper(
            io.BytesIO(raw), encoding="utf-8", errors="surrogateescape"
        )
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", stdin), redirect_stdout(stdout), redirect_stderr(stderr):
            code = self.portal.main(["pair", "desktop", "--json"])

        self.assertEqual(code, 2)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["error"]["kind"], "invalid_usage")
        self.assertIn("PNG", payload["error"]["message"])
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_deep_link_is_invalid_usage(self):
        code, out, _ = self.run_cli(
            ["pair", "desktop", "--json"], "opencode://pair?code=abc"
        )

        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertEqual(payload["error"]["kind"], "invalid_usage")
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_existing_alias_is_updated_without_duplicate(self):
        server = self.start()
        base = server_base(server)
        self.add_instance("desktop", "https://old.example", token="token-antigo")
        self.allow_loopback_link()

        code, _, _ = self.run_cli(
            ["pair", "desktop", "--json"], connect_link(base, "code-5")
        )

        self.assertEqual(code, 0)
        registry = self.portal.registry_load()
        self.assertEqual(list(registry), ["desktop"])
        self.assertEqual(registry["desktop"]["url"], base)
        self.assertEqual(self.portal.token_read("desktop"), FIXTURE_TOKEN)

    def test_all_urls_failing_preserves_existing_registration(self):
        self.add_instance("desktop", "https://old.example", token="token-antigo")
        self.allow_loopback_link()

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--json"], connect_link(closed_base(), "code-6")
        )

        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["error"]["kind"], "offline")
        registry = self.portal.registry_load()
        self.assertEqual(registry["desktop"]["url"], "https://old.example")
        self.assertEqual(self.portal.token_read("desktop"), "token-antigo")

    def test_invalid_registry_does_not_consume_code_or_token(self):
        server = self.start()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        registry = self.data_dir / "instances.json"
        registry.write_bytes(b"{corrompido")
        registry.chmod(0o600)
        self.allow_loopback_link()

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--json"],
            connect_link(server_base(server), "code-9"),
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_state")
        self.assertNotIn(("GET", "/auth/connect/code-9"), server.requests)
        self.assertEqual(registry.read_bytes(), b"{corrompido")
        self.assertFalse(self.token_path().exists())

    def test_info_failure_still_stores_token(self):
        server = self.start()
        base = server_base(server)
        server.add_raw_route("GET", "/api/info", 503, b"indisponivel", "text/plain")
        self.allow_loopback_link()

        code, _, _ = self.run_cli(
            ["pair", "desktop", "--json"], connect_link(base, "code-7")
        )

        self.assertEqual(code, 0)
        entry = self.portal.registry_load()["desktop"]
        self.assertIsNone(entry["hostname"])
        self.assertIsNone(entry["version"])
        self.assertEqual(self.token_path().read_text(encoding="utf-8").strip(), FIXTURE_TOKEN)

    def test_private_http_warns_on_stderr(self):
        server = self.start()
        base = server_base(server)
        self.allow_loopback_link()

        code, _, err = self.run_cli(
            ["pair", "desktop"], connect_link(base, "code-8")
        )

        self.assertEqual(code, 0)
        self.assertIn("aviso", err)
        self.assertIn("http://", err)


if __name__ == "__main__":
    unittest.main()
