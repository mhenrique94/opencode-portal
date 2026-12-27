"""Testes de isolamento entre dois chats com estados e filas próprios."""

import json
import os
import threading
import unittest
from unittest import mock

from cli_base import active_state, server_base
from e2e_support import PortalScenario
from mock_server import FIXTURE_TOKEN
from transport_base import TransportTestCase


class TwoChatsTest(TransportTestCase):
    def setUp(self):
        super().setUp()
        self.server = self.start()
        self.add_instance(
            "desktop", server_base(self.server), token=FIXTURE_TOKEN
        )
        self.scenario = PortalScenario(
            self.server, session_id="ses_def", title="Outra"
        )
        self.write_state("chat-1", "ses_abc", "Parser remoto")
        self.write_state("chat-2", "ses_def", "Outra")

    def chat_env(self, key):
        return mock.patch.dict(os.environ, {"OPENCODE_SESSION_ID": key})

    def state_file(self, key):
        return self.data_dir / f"active-{key}.json"

    def queue_file(self, key):
        return self.data_dir / f"pending-{key}.json"

    def queue_items(self, key):
        path = self.queue_file(key)
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))["items"]

    def write_state(self, key, session_id, title):
        with self.chat_env(key):
            self.portal.state_write(
                active_state(
                    self.server, sessionID=session_id, title=title
                )
            )

    def append_item(self, key, item_id, status="queued"):
        with self.chat_env(key):
            self.portal.queue_append(
                {"kind": "prompt", "id": item_id, "status": status}
            )

    def test_states_and_queues_are_independent(self):
        self.append_item("chat-1", "msg_chat1")
        self.append_item("chat-2", "msg_chat2")

        self.assertEqual(
            json.loads(self.state_file("chat-1").read_text())["sessionID"],
            "ses_abc",
        )
        self.assertEqual(
            json.loads(self.state_file("chat-2").read_text())["sessionID"],
            "ses_def",
        )
        self.assertEqual(self.queue_items("chat-1")[0]["id"], "msg_chat1")
        self.assertEqual(self.queue_items("chat-2")[0]["id"], "msg_chat2")

    def test_off_in_one_chat_preserves_the_other(self):
        self.append_item("chat-1", "msg_chat1")
        self.append_item("chat-2", "msg_chat2")

        with self.chat_env("chat-1"):
            code, out, _ = self.run_cli_without_leak(["off", "--json"])

        self.assertEqual(code, 0, out)
        self.assertFalse(self.state_file("chat-1").exists())
        self.assertFalse(self.queue_file("chat-1").exists())
        self.assertTrue(self.state_file("chat-2").exists())
        self.assertTrue(self.queue_file("chat-2").exists())
        self.assertEqual(
            json.loads(self.state_file("chat-2").read_text())["sessionID"],
            "ses_def",
        )
        self.assertEqual(self.queue_items("chat-2")[0]["id"], "msg_chat2")

    def test_send_in_one_chat_ignores_the_other_queue(self):
        self.append_item("chat-1", "msg_chat1", status="in_flight")
        results = {}

        def worker():
            with self.chat_env("chat-2"):
                results["result"] = self.run_cli(["send", "--json"], "oi chat 2")

        thread = threading.Thread(target=worker, daemon=True)
        try:
            thread.start()
            thread.join(10)
            self.assertFalse(thread.is_alive(), "send do chat 2 ficou bloqueado")
        finally:
            thread.join(5)

        code, out, err = results["result"]
        self.assertEqual(code, 0, out + err)
        self.assert_token_not_leaked(out, err)
        self.assertEqual(json.loads(out), {"ok": True, "text": "resposta 1"})
        self.assertEqual(self.scenario.prompts[-1]["text"], "oi chat 2")
        posts = [
            request for request in self.server.requests if request[0] == "POST"
        ]
        self.assertIn(("POST", "/api/session/ses_def/prompt"), posts)
        self.assertNotIn(("POST", "/api/session/ses_abc/prompt"), posts)
        self.assertEqual(self.queue_items("chat-1")[0]["id"], "msg_chat1")
        self.assertFalse(self.queue_file("chat-2").exists())

    def test_removing_a_queue_item_does_not_touch_the_other_chat(self):
        self.append_item("chat-1", "msg_shared")
        self.append_item("chat-2", "msg_shared")

        with self.chat_env("chat-1"):
            self.portal.queue_remove("msg_shared")

        self.assertEqual(self.queue_items("chat-1"), [])
        self.assertEqual(self.queue_items("chat-2")[0]["id"], "msg_shared")


if __name__ == "__main__":
    unittest.main()
