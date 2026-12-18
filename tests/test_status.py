import json
import os
import unittest
from unittest import mock

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN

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


class StatusTest(PortalCliTestCase):
    def state_file(self):
        return self.data_dir / "active-chat-1.json"

    def test_active_status_reads_local_state_without_network(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.portal.state_write(dict(ACTIVE_STATE))
        self.portal.queue_append(
            {"kind": "prompt", "id": "msg_1", "status": "in_flight"}
        )
        self.portal.queue_append({"kind": "prompt", "id": "msg_2", "status": "queued"})

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(
            json.loads(out),
            {
                "ok": True,
                "active": True,
                "alias": "desktop",
                "sessionID": "ses_abc",
                "title": "Parser remoto",
                "directory": "/home/u/proj",
                "queue": {"inFlight": True, "queued": 1},
            },
        )
        self.assertEqual(server.requests, [])

    def test_empty_queue_reports_no_in_flight(self):
        self.portal.state_write(dict(ACTIVE_STATE))

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["queue"], {"inFlight": False, "queued": 0})

    def test_session_item_does_not_count_as_in_flight(self):
        self.portal.state_write(dict(ACTIVE_STATE))
        self.portal.queue_append(
            {"kind": "session", "id": "ses_new", "status": "in_flight"}
        )

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["queue"], {"inFlight": False, "queued": 0})

    def test_failed_item_does_not_hide_in_flight(self):
        self.portal.state_write(dict(ACTIVE_STATE))
        self.portal.queue_append({"kind": "prompt", "id": "msg_1", "status": "failed"})
        self.portal.queue_append({"kind": "prompt", "id": "msg_2", "status": "in_flight"})
        self.portal.queue_append({"kind": "prompt", "id": "msg_3", "status": "queued"})

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["queue"], {"inFlight": True, "queued": 1})

    def test_active_status_text_shows_alias_and_title(self):
        self.portal.state_write(dict(ACTIVE_STATE))

        code, out, _ = self.run_cli(["status"])

        self.assertEqual(code, 0)
        self.assertIn("desktop", out)
        self.assertIn("Parser remoto", out)
        self.assertIn("/home/u/proj", out)

    def test_without_chat_id_exits_1(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("OPENCODE_SESSION_ID", None)
            code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})

    def test_without_state_exits_1(self):
        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), {"ok": True, "active": False})

    def test_invalid_state_exits_2(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_file().write_text("{not json", encoding="utf-8")

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["kind"], "invalid_state")

    def test_state_without_required_fields_exits_2(self):
        self.portal.state_write({"alias": "desktop"})

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_state")

    def test_invalid_queue_exits_2(self):
        self.portal.state_write(dict(ACTIVE_STATE))
        (self.data_dir / "pending-chat-1.json").write_text(
            "{not json", encoding="utf-8"
        )

        code, out, _ = self.run_cli(["status", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_state")
