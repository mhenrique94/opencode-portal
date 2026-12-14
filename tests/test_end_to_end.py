"""Teste de integração ponta a ponta do transporte contra o servidor mock."""

import json
import os
import stat
import subprocess
import sys
import threading
import time
import unittest

from e2e_support import PortalScenarioTestCase
from helpers import PORTAL_PATH
from mock_server import FIXTURE_HOSTNAME, FIXTURE_TOKEN, FIXTURE_VERSION
from transport_base import (
    form_item,
    permission_item,
)


class EndToEndTest(PortalScenarioTestCase):
    def run_ok(self, argv, stdin_text=""):
        code, out, err = self.run_cli_without_leak(argv, stdin_text)
        self.assertEqual(code, 0, out + err)
        return out

    def queue_items(self):
        path = self.portal.queue_path()
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))["items"]

    def test_full_transport_flow_against_mock(self):
        out = self.run_ok(
            ["pair", "desktop", "--json"],
            f"{self.base}/auth/connect/e2e-code",
        )

        self.assertEqual(json.loads(out)["alias"], "desktop")
        self.assertEqual(json.loads(out)["url"], self.base)
        token_path = self.token_path()
        self.assertEqual(stat.S_IMODE(token_path.stat().st_mode), 0o600)
        self.assertEqual(
            token_path.read_text(encoding="utf-8").strip(), FIXTURE_TOKEN
        )

        out = self.run_ok(["list", "--json"])

        instance = json.loads(out)["instances"][0]
        self.assertEqual(instance["status"], "online")
        self.assertEqual(instance["hostname"], FIXTURE_HOSTNAME)
        self.assertEqual(instance["version"], FIXTURE_VERSION)

        out = self.run_ok(["sessions", "desktop", "--json"])

        sessions = json.loads(out)["sessions"]
        self.assertEqual(sessions[0]["id"], "ses_abc")

        out = self.run_ok(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(json.loads(out)["sessionID"], "ses_abc")
        self.assertEqual(self.portal.state_load()["title"], "Parser remoto")

        out = self.run_ok(["send", "--json"], "olá host")

        self.assertEqual(json.loads(out), {"ok": True, "text": "resposta 1"})
        self.assertEqual(self.scenario.prompts[-1]["text"], "olá host")
        self.assertFalse(self.portal.queue_path().exists())

        out = self.run_ok(["command", "implement", "tarefa", "--json"])

        self.assertEqual(json.loads(out), {"ok": True, "text": "resposta 2"})
        self.assertEqual(
            self.scenario.commands[-1],
            {"name": "implement", "text": "tarefa"},
        )
        self.assertFalse(self.portal.queue_path().exists())

        self.scenario.pending_form = form_item()
        code, out, err = self.run_cli_without_leak(
            ["send", "--json"], "precisa decidir"
        )

        self.assertEqual(code, 4)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "question")
        self.assertEqual(error["source"], "precheck")
        self.assertEqual(error["form"]["id"], "frm_1")
        self.assertEqual(len(self.scenario.prompts), 1)
        self.assertFalse(self.portal.queue_path().exists())
        self.assert_token_not_leaked(out, err)

        self.run_ok(
            ["answer", "frm_1", "--session", "ses_abc", "--json"],
            '{"color": "red"}',
        )
        self.assertEqual(
            self.scenario.form_replies[-1], {"answer": {"color": "red"}}
        )

        self.scenario.pending_permission = permission_item(required=True)
        code, out, err = self.run_cli_without_leak(
            ["send", "--json"], "autoriza"
        )

        self.assertEqual(code, 4)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "permission_required")
        self.assertEqual(error["source"], "precheck")
        self.assertEqual(error["permission"]["id"], "per_1")
        self.assertEqual(len(self.scenario.prompts), 1)
        self.assertFalse(self.portal.queue_path().exists())
        self.assert_token_not_leaked(out, err)

        self.run_ok(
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
        self.assertEqual(
            self.scenario.permission_replies[-1], {"decision": "once"}
        )

        out = self.run_ok(["send", "--json"], "fim")

        self.assertEqual(json.loads(out), {"ok": True, "text": "resposta 3"})
        self.assertEqual(self.scenario.prompts[-1]["text"], "fim")
        self.assertFalse(self.portal.queue_path().exists())

        out = self.run_ok(["status", "--json"])

        status = json.loads(out)
        self.assertTrue(status["active"])
        self.assertEqual(status["sessionID"], "ses_abc")
        self.assertEqual(status["queue"], {"inFlight": False, "queued": 0})

        out = self.run_ok(["off", "--json"])

        self.assertEqual(json.loads(out), {"ok": True, "active": False})
        self.assertFalse(self.portal.state_path().exists())
        self.assertFalse(self.portal.queue_path().exists())

    def test_two_concurrent_sends_wait_and_receive_their_own_text(self):
        self.connect(self.server)
        gate = threading.Event()
        wait_calls = {"count": 0}

        def wait(handler, body):
            wait_calls["count"] += 1
            if wait_calls["count"] == 1:
                gate.wait(15)
            return 204, None

        self.server.add_route(
            "POST", "/api/experimental/session/ses_abc/wait", wait
        )
        env = dict(os.environ)
        results = {}

        def run_send(text):
            results[text] = subprocess.run(
                [sys.executable, str(PORTAL_PATH), "send", "--json"],
                input=text,
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )

        first = threading.Thread(target=run_send, args=("primeira",), daemon=True)
        second = threading.Thread(target=run_send, args=("segunda",), daemon=True)
        try:
            first.start()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and not self.scenario.prompts:
                time.sleep(0.01)
            self.assertEqual(len(self.scenario.prompts), 1)

            second.start()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and len(self.queue_items()) < 2:
                time.sleep(0.01)
            self.assertEqual(len(self.queue_items()), 2)

            gate.set()
            first.join(30)
            second.join(30)
        finally:
            gate.set()
            first.join(5)
            second.join(5)

        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())

        first_result = results["primeira"]
        second_result = results["segunda"]
        self.assertEqual(first_result.returncode, 0, first_result.stderr)
        self.assertEqual(second_result.returncode, 0, second_result.stderr)
        self.assertEqual(
            json.loads(first_result.stdout), {"ok": True, "text": "resposta 1"}
        )
        self.assertEqual(
            json.loads(second_result.stdout), {"ok": True, "text": "resposta 2"}
        )
        self.assertEqual(
            [prompt["text"] for prompt in self.scenario.prompts],
            ["primeira", "segunda"],
        )
        self.assertFalse(self.portal.queue_path().exists())
        self.assert_token_not_leaked(first_result.stdout, first_result.stderr)
        self.assert_token_not_leaked(second_result.stdout, second_result.stderr)


if __name__ == "__main__":
    unittest.main()
