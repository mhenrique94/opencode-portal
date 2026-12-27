import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, server_base
from helpers import load_portal
from mock_server import FIXTURE_TOKEN


class VersionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def test_version_format(self):
        self.assertRegex(self.portal.VERSION, r"^\d+\.\d+\.\d+$")

    def test_main_version_prints_once(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = self.portal.main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), f"oc-portal {self.portal.VERSION}\n")
        self.assertEqual(stderr.getvalue(), "")

    def test_main_version_json_is_single_document(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = self.portal.main(["--version", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"ok": True, "version": self.portal.VERSION},
        )
        self.assertEqual(stderr.getvalue(), "")


class DispatchTest(PortalCliTestCase):
    def test_json_before_subcommand(self):
        code, out, err = self.run_cli(["--json", "off"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})
        self.assertEqual(err, "")

    def test_json_after_subcommand(self):
        code, out, err = self.run_cli(["off", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})
        self.assertEqual(err, "")

    def test_double_dash_passes_literal_argument(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        server.add_route(
            "GET",
            "/api/fs/list",
            lambda handler, body: (
                200,
                {"location": {"directory": "/home/u/proj"}, "data": []},
            ),
        )

        code, _, _ = self.run_cli(["browse", "desktop", "--", "-relativo"])

        self.assertEqual(code, 0)
        query = parse_qs(urlsplit(server.raw_paths[-1]).query)
        self.assertEqual(query["path"], ["/home/u/proj/-relativo"])

    def test_double_dash_keeps_json_as_literal(self):
        self.add_instance("desktop", "http://127.0.0.1:1")

        code, out, err = self.run_cli(["browse", "desktop", "--", "/srv", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("erro: "))

    def test_help_after_subcommand(self):
        code, out, err = self.run_cli(["status", "--help"])

        self.assertEqual(code, 0)
        self.assertIn("uso: oc-portal", out)
        self.assertEqual(err, "")

    def test_help_documents_global_flags(self):
        code, out, err = self.run_cli(["--help"])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("--json", out)
        self.assertIn("--version", out)
        self.assertIn("argumento literal", out)

    def test_json_help_is_a_single_document(self):
        code, out, err = self.run_cli(["--json", "--help"])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertIn("--json", payload["usage"])

    def test_double_dash_version_is_literal(self):
        code, out, err = self.run_cli(["--", "--version"])

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("desconhecido", err)

    def test_double_dash_help_is_literal(self):
        code, out, err = self.run_cli(["--", "--help"])

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("desconhecido", err)

    def test_unknown_subcommand_is_invalid_usage(self):
        code, out, err = self.run_cli(["voar", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(err, "")

    def test_literal_option_names_are_not_flags(self):
        lit = self.portal._Literal
        self.assertEqual(
            self.portal._parse_pair_args([lit("--url")]), ("--url", None)
        )
        self.assertEqual(
            self.portal._parse_sessions_args([lit("--limit")]),
            ("--limit", self.portal._SESSIONS_DEFAULT_LIMIT),
        )
        opts = self.portal._parse_use_args([lit("--new-dir"), "/srv"])
        self.assertEqual(opts["alias"], "--new-dir")
        self.assertIsNone(opts["new_dir"])
        self.assertEqual(opts["session_id"], "/srv")

    def test_answer_literal_session_is_positional(self):
        lit = self.portal._Literal
        self.assertEqual(
            self.portal._parse_answer_args([lit("--session")]),
            ("--session", None),
        )

    def test_permit_literal_decision_is_not_option(self):
        lit = self.portal._Literal
        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal._parse_permit_args(
                [lit("--message"), "oi", "req-1", "--decision", "once"]
            )
        self.assertEqual(ctx.exception.kind, "invalid_usage")

    def test_send_double_dash_retry_is_invalid_usage(self):
        code, out, _ = self.run_cli(["--json", "send", "--", "--retry"], stdin_text="oi")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")

    def test_repeated_limit_is_invalid_usage(self):
        code, out, _ = self.run_cli(
            ["sessions", "desktop", "--limit", "1", "--limit", "2", "--json"]
        )
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")

    def test_missing_python_is_missing_dependency(self):
        with mock.patch.object(self.portal.sys, "version_info", (3, 9, 0)):
            code, out, err = self.run_cli(["--version", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "missing_dependency")
        self.assertEqual(err, "")

    def test_missing_fcntl_is_missing_dependency(self):
        with mock.patch.object(self.portal, "fcntl", None):
            code, out, _ = self.run_cli(["status", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "missing_dependency")

    def test_stdin_is_read_by_the_command(self):
        server = self.start()

        code, out, _ = self.run_cli(
            ["pair", "desktop", "--url", server_base(server), "--json"],
            stdin_text=FIXTURE_TOKEN + "\n",
        )

        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["ok"])
        self.assertEqual(
            self.token_path().read_text(encoding="utf-8").strip(), FIXTURE_TOKEN
        )


if __name__ == "__main__":
    unittest.main()
