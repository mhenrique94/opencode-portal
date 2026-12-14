"""Testes de erros do transporte e exit codes (R-16)."""

import json
import time

from cli_base import closed_base
from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    idle_item,
)


class TransportErrorsTest(TransportTestCase):
    def seed_prompt(self, text="texto", status="failed"):
        item = {
            "kind": "prompt",
            "id": "msg_retry",
            "sessionID": "ses_abc",
            "textHash": self.portal._sha256_text(text),
            "status": status,
            "startedAt": "2026-12-13T00:00:00-03:00",
            "baselineID": "msg_base",
            "promptCreatedAt": HOST_CLOCK,
        }
        self.portal.queue_append(item)
        return item

    def queue_items(self):
        path = self.portal.queue_path()
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))["items"]

    def test_send_without_active_state_guides_connect(self):
        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 2)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "not_connected")
        self.assertIn("use", error["message"])

    def test_send_offline_preserves_state_and_queue(self):
        server = self.start()
        self.connect(server)
        self.seed_prompt()
        self.add_instance("desktop", closed_base())

        code, out, _ = self.run_cli(
            ["send", "--retry", "--json"], "texto"
        )

        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["error"]["kind"], "offline")
        self.assertTrue(self.portal.state_path().exists())
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")

    def test_mid_turn_error_retry_reuses_message_id(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_messages(server)
        prompt_ids = []

        def prompt_handler(request, body):
            payload = json.loads(body.decode("utf-8"))
            prompt_ids.append(payload["id"])
            return 200, {
                "data": {
                    "id": "msg_canonical",
                    "sessionID": "ses_abc",
                    "time": {"created": HOST_CLOCK},
                    "type": "user",
                    "payload": {"text": payload["text"]},
                    "delivery": "steer",
                }
            }

        server.add_route(
            "POST", "/api/session/ses_abc/prompt", prompt_handler
        )
        server.add_route(
            "POST",
            "/api/experimental/session/ses_abc/wait",
            lambda handler, body: (500, {"message": "boom"}),
        )

        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")
        self.assertEqual(prompt_ids, [items[0]["id"]])

        server.add_route(
            "POST",
            "/api/experimental/session/ses_abc/wait",
            lambda handler, body: (204, None),
        )
        self.add_messages(
            server,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[
                assistant_item("msg_answer", HOST_CLOCK + 10, text="pronto")
            ],
        )

        code, out, _ = self.run_cli(
            ["send", "--retry", "--json"], "texto"
        )

        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["text"], "pronto")
        self.assertEqual(len(prompt_ids), 2)
        self.assertEqual(prompt_ids[0], prompt_ids[1])
        self.assertFalse(self.portal.queue_path().exists())

    def test_unauthorized_exit_3_keeps_token_and_state(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (401, {"message": "unauthorized"}),
        )

        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["error"]["kind"], "unauthorized")
        self.assertTrue(self.token_path().exists())
        self.assertTrue(self.portal.state_path().exists())
        self.assertFalse(self.portal.queue_path().exists())

    def test_session_not_found_exit_4_preserves_state(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (404, {"message": "not found"}),
        )

        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 4)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "session_not_found")
        self.assertIn("off", error["message"])
        self.assertTrue(self.portal.state_path().exists())

    def test_server_error_is_remote_error_exit_4(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (500, {"message": "boom"}),
        )

        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")

    def test_bad_gateway_html_is_remote_error_exit_4(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_raw_route(
            "GET",
            "/api/session/ses_abc",
            502,
            b"<html><body>bad gateway</body></html>",
        )

        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 4, out)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")

    def test_timeout_exit_5_preserves_item(self):
        self.patch_portal("_TRANSPORT_TIMEOUT", 0.2)
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)

        def slow_prompt(request, body):
            time.sleep(0.6)
            return 200, {"data": {}}

        server.add_route("POST", "/api/session/ses_abc/prompt", slow_prompt)

        code, out, _ = self.run_cli(["send", "--json"], "texto")

        self.assertEqual(code, 5)
        self.assertEqual(json.loads(out)["error"]["kind"], "timeout")
        self.assertTrue(self.portal.state_path().exists())
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")
