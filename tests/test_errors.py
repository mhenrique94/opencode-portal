"""Testes do envelope de erro e do mapa de exit codes."""

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN

EXPECTED_EXIT_CODES = {
    "invalid_usage": 2,
    "missing_dependency": 2,
    "not_connected": 2,
    "state_changed": 2,
    "invalid_state": 2,
    "unknown_alias": 2,
    "invalid_url": 2,
    "invalid_answer": 2,
    "offline": 3,
    "unauthorized": 3,
    "session_not_found": 4,
    "command_not_found": 4,
    "busy": 4,
    "question": 4,
    "permission_required": 4,
    "prompt_conflict": 4,
    "no_response": 4,
    "remote_error": 4,
    "internal_error": 4,
    "timeout": 5,
}


class ExitCodeMapTest(PortalCliTestCase):
    def test_map_matches_design(self):
        self.assertEqual(self.portal._EXIT_CODES, EXPECTED_EXIT_CODES)


class ErrorEnvelopeTest(PortalCliTestCase):
    def test_json_error_envelope(self):
        code, out, err = self.run_cli(
            ["use", "nao-existe", "ses_abc", "--json"]
        )

        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["kind"], "unknown_alias")
        self.assertIsInstance(payload["error"]["message"], str)
        self.assertTrue(payload["error"]["message"])
        self.assertNotIn("status", payload["error"])
        self.assertEqual(err, "")

    def test_json_error_prints_a_single_document(self):
        _, out, _ = self.run_cli(["use", "nao-existe", "ses_abc", "--json"])

        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertIsInstance(json.loads(out), dict)

    def test_json_error_carries_remote_status(self):
        server = self.start()
        base = server_base(server)
        self.add_instance("desktop", base, token=FIXTURE_TOKEN)
        server.add_route("GET", "/api/session", lambda handler, body: (500, {}))

        code, out, _ = self.run_cli(["sessions", "desktop", "--json"])

        self.assertEqual(code, 4)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "remote_error")
        self.assertEqual(error["status"], 500)

    def test_json_error_merges_structured_details(self):
        error = self.portal.PortalError(
            "question",
            "O host aguarda uma resposta no formulário.",
            details={
                "source": "precheck",
                "form": {"id": "frm_1", "title": "Pergunta"},
            },
        )
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = self.portal._report_error(error, True)

        self.assertEqual(code, 4)
        payload = json.loads(stdout.getvalue())
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["kind"], "question")
        self.assertEqual(payload["error"]["source"], "precheck")
        self.assertEqual(payload["error"]["form"]["id"], "frm_1")

    def test_human_error_goes_to_stderr(self):
        code, out, err = self.run_cli(["use", "nao-existe", "ses_abc"])

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("erro: "))
        self.assertIn("nao-existe", err)

    def test_empty_stdin_without_connection_is_invalid_usage(self):
        code, out, err = self.run_cli(["send", "--json"], stdin_text="  \n\t")

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(err, "")

    def test_unexpected_failure_is_internal_error(self):
        with mock.patch.object(
            self.portal, "registry_get", side_effect=RuntimeError("boom")
        ):
            code, out, err = self.run_cli(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "internal_error")
        self.assertEqual(err, "")


if __name__ == "__main__":
    unittest.main()
