"""Testes de vazamento do token em stdout, stderr, JSON e argv."""

import stat
import unittest

from cli_base import closed_base
from e2e_support import PortalScenarioTestCase
from mock_server import FIXTURE_TOKEN
from transport_base import (
    form_item,
    permission_item,
)


class LeakTest(PortalScenarioTestCase):
    def test_pair_and_read_commands_never_print_token(self):
        code, out, _ = self.run_cli_without_leak(
            ["pair", "desktop", "--json"],
            f"{self.base}/auth/connect/leak-code",
        )

        self.assertEqual(code, 0, out)
        self.assertEqual(
            self.token_path().read_text(encoding="utf-8").strip(),
            FIXTURE_TOKEN,
        )

        code, out, _ = self.run_cli_without_leak(
            ["pair", "pc-url", "--url", self.base, "--json"],
            FIXTURE_TOKEN + "\n",
        )

        self.assertEqual(code, 0, out)
        self.assertEqual(
            stat.S_IMODE(self.token_path("pc-url").stat().st_mode), 0o600
        )

        for argv in (["list", "--json"], ["list"]):
            code, _, _ = self.run_cli_without_leak(argv)
            self.assertEqual(code, 0)

        for argv in (
            ["sessions", "desktop", "--json"],
            ["sessions", "desktop"],
        ):
            code, _, _ = self.run_cli_without_leak(argv)
            self.assertEqual(code, 0)

        code, _, _ = self.run_cli_without_leak(
            ["use", "desktop", "ses_abc", "--json"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(self.portal.state_load()["sessionID"], "ses_abc")

        self.server.add_route(
            "GET", "/api/command", lambda handler, body: (200, {"data": []})
        )
        self.server.add_route(
            "GET", "/api/skill", lambda handler, body: (200, {"data": []})
        )
        for argv in (["doctor", "desktop", "--json"], ["doctor", "desktop"]):
            code, out, _ = self.run_cli_without_leak(argv)
            self.assertEqual(code, 0, out)

        for argv in (["status", "--json"], ["status"]):
            code, _, _ = self.run_cli_without_leak(argv)
            self.assertEqual(code, 0)

        for argv in (["off", "--json"], ["off"]):
            code, _, _ = self.run_cli_without_leak(argv)
            self.assertEqual(code, 0)

        code, _, _ = self.run_cli_without_leak(
            ["pair", "desktop", "--url", self.base, "--json"],
            "token-errado\n",
        )
        self.assertEqual(code, 3)

    def test_transport_commands_never_print_token(self):
        self.connect(self.server)

        code, out, _ = self.run_cli_without_leak(["send", "--json"], "olá host")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.portal.queue_path().exists())

        code, out, _ = self.run_cli_without_leak(
            ["command", "implement", "tarefa", "--json"]
        )
        self.assertEqual(code, 0, out)
        self.assertFalse(self.portal.queue_path().exists())

        self.scenario.pending_form = form_item()
        code, out, _ = self.run_cli_without_leak(
            ["send", "--json"], "precisa decidir"
        )
        self.assertEqual(code, 4, out)

        code, out, _ = self.run_cli_without_leak(
            ["answer", "frm_1", "--session", "ses_abc", "--json"],
            '{"color": "red"}',
        )
        self.assertEqual(code, 0, out)

        self.scenario.pending_permission = permission_item(required=True)
        code, out, _ = self.run_cli_without_leak(["send", "--json"], "autoriza")
        self.assertEqual(code, 4, out)

        code, out, _ = self.run_cli_without_leak(
            [
                "permit",
                "per_1",
                "--decision",
                "once",
                "--session",
                "ses_abc",
                "--json",
            ]
        )
        self.assertEqual(code, 0, out)

        code, out, _ = self.run_cli_without_leak(["send", "--json"], "fim")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.portal.queue_path().exists())

        code, _, _ = self.run_cli_without_leak(["status", "--json"])
        self.assertEqual(code, 0)
        code, _, _ = self.run_cli_without_leak(["off", "--json"])
        self.assertEqual(code, 0)

    def test_transport_errors_never_print_token(self):
        self.connect(self.server)
        self.server.add_raw_route(
            "GET",
            "/api/session/ses_abc",
            401,
            b'{"message": "unauthorized"}',
            "application/json",
        )

        code, out, _ = self.run_cli_without_leak(["send", "--json"], "olá host")

        self.assertEqual(code, 3, out)
        self.assertIn("unauthorized", out)
        self.assertFalse(self.portal.queue_path().exists())

    def test_token_is_not_accepted_from_argv(self):
        code, out, err = self.run_cli(
            ["pair", "desktop", "--url", closed_base(), FIXTURE_TOKEN], ""
        )

        self.assertEqual(code, 2)
        self.assert_token_not_leaked(out, err)
        self.assertFalse(self.token_path().exists())

        commands = (
            ["list", "--token", FIXTURE_TOKEN],
            ["status", "--token", FIXTURE_TOKEN],
            ["off", "--token", FIXTURE_TOKEN],
            ["sessions", "desktop", "--token", FIXTURE_TOKEN],
            ["use", "desktop", "ses_abc", "--token", FIXTURE_TOKEN],
            ["send", "--token", FIXTURE_TOKEN],
            ["command", "--token", FIXTURE_TOKEN],
            ["doctor", "desktop", "--token", FIXTURE_TOKEN],
            ["answer", "frm_1", "--token", FIXTURE_TOKEN],
            [
                "permit",
                "per_1",
                "--decision",
                "once",
                "--token",
                FIXTURE_TOKEN,
            ],
        )
        for argv in commands:
            with self.subTest(argv=argv[0]):
                code, out, err = self.run_cli(argv, "")
                self.assertEqual(code, 2, out + err)
                self.assert_token_not_leaked(out, err)


if __name__ == "__main__":
    unittest.main()
