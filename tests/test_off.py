import json
import os
import unittest
from unittest import mock

from cli_base import PortalCliTestCase

ACTIVE_STATE = {
    "alias": "desktop",
    "url": "http://127.0.0.1:1",
    "tokenFile": "desktop.token",
    "sessionID": "ses_abc",
    "title": "Parser remoto",
    "directory": "/home/u/proj",
    "auto": True,
    "connectedAt": "2026-12-13T00:00:00-03:00",
}


class OffTest(PortalCliTestCase):
    def state_file(self):
        return self.data_dir / "active-chat-1.json"

    def test_off_removes_state_and_queue(self):
        self.portal.state_write(dict(ACTIVE_STATE))
        self.portal.queue_append(
            {"kind": "prompt", "id": "msg_1", "status": "in_flight"}
        )

        code, out, _ = self.run_cli(["off", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})
        self.assertFalse(self.state_file().exists())
        self.assertFalse(self.portal.queue_path().exists())

    def test_off_is_idempotent(self):
        code, out, _ = self.run_cli(["off", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})

        code, out, _ = self.run_cli(["off", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})

    def test_off_removes_queue_even_without_state(self):
        self.portal.queue_append(
            {"kind": "command", "name": "implement", "status": "queued"}
        )

        code, _, _ = self.run_cli(["off"])

        self.assertEqual(code, 0)
        self.assertFalse(self.portal.queue_path().exists())

    def test_off_text_confirms_disconnection(self):
        self.portal.state_write(dict(ACTIVE_STATE))

        code, out, _ = self.run_cli(["off"])

        self.assertEqual(code, 0)
        self.assertIn("desconectado", out)

    def test_off_without_chat_id_exits_2(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("OPENCODE_SESSION_ID", None)
            code, out, _ = self.run_cli(["off", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
