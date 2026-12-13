import json
import os
import stat
import unittest
from unittest import mock

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN


def session_data(
    session_id="ses_abc",
    title="Parser remoto",
    directory="/home/u/proj",
    **extra,
):
    data = {
        "id": session_id,
        "title": title,
        "location": {"directory": directory},
        "time": {"created": 1765000000000, "updated": 1765000900000},
        "projectID": "proj-1",
    }
    data.update(extra)
    return data


class UseTest(PortalCliTestCase):
    def add_session(self, server, data):
        server.add_route(
            "GET",
            f"/api/session/{data['id']}",
            lambda handler, body: (200, {"data": data}),
        )

    def connect(self, server):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )

    def state_file(self, chat="chat-1"):
        return self.data_dir / f"active-{chat}.json"

    def read_state(self, chat="chat-1"):
        return json.loads(self.state_file(chat).read_text(encoding="utf-8"))

    def test_writes_state_for_current_chat(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data())

        code, out, err = self.run_cli(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(
            payload,
            {
                "ok": True,
                "alias": "desktop",
                "hostname": "mock-host",
                "sessionID": "ses_abc",
                "title": "Parser remoto",
                "directory": "/home/u/proj",
                "auto": True,
            },
        )
        state = self.read_state()
        self.assertEqual(state["alias"], "desktop")
        self.assertEqual(state["url"], server_base(server))
        self.assertEqual(state["tokenFile"], "desktop.token")
        self.assertEqual(state["sessionID"], "ses_abc")
        self.assertEqual(state["title"], "Parser remoto")
        self.assertEqual(state["directory"], "/home/u/proj")
        self.assertTrue(state["auto"])
        self.assertIn("connectedAt", state)
        mode = stat.S_IMODE(self.state_file().stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertIn(("GET", "/api/session/ses_abc"), server.requests)
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_text_confirms_alias_hostname_and_title(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data())

        code, out, _ = self.run_cli(["use", "desktop", "ses_abc"])

        self.assertEqual(code, 0)
        self.assertIn("Conectado: desktop (mock-host) / Parser remoto", out)
        self.assertIn("auto-aprovação ativa", out)
        self.assertIn('"desconecte" encerra', out)

    def test_ask_disables_auto_approval(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data())

        code, out, _ = self.run_cli(["use", "desktop", "ses_abc", "--ask"])

        self.assertEqual(code, 0)
        self.assertFalse(self.read_state()["auto"])
        self.assertIn("permissões serão reportadas", out)
        self.assertIn("nada será auto-aprovado", out)

    def test_auto_flag_keeps_auto_approval(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data())

        code, _, _ = self.run_cli(["use", "desktop", "ses_abc", "--auto"])

        self.assertEqual(code, 0)
        self.assertTrue(self.read_state()["auto"])

    def test_ask_and_auto_together_are_rejected(self):
        code, out, _ = self.run_cli(
            ["use", "desktop", "ses_abc", "--ask", "--auto", "--json"]
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(self.state_file().exists())

    def test_child_session_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data(parentID="ses_parent"))

        code, out, _ = self.run_cli(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(self.state_file().exists())

    def test_archived_session_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_session(
            server,
            session_data(time={"created": 1765000000000, "archived": 1765000900000}),
        )

        code, out, _ = self.run_cli(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(self.state_file().exists())

    def test_archived_false_is_not_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_session(
            server,
            session_data(
                time={"created": 1765000000000, "archived": False}
            ),
        )

        code, _, _ = self.run_cli(["use", "desktop", "ses_abc"])

        self.assertEqual(code, 0)
        self.assertEqual(self.read_state()["sessionID"], "ses_abc")

    def test_missing_session_is_not_found(self):
        server = self.start()
        self.connect(server)

        code, out, _ = self.run_cli(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "session_not_found")
        self.assertFalse(self.state_file().exists())

    def test_use_clears_pending_queue(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data())
        self.portal.queue_append({"kind": "prompt", "id": "msg_1", "status": "queued"})

        code, _, _ = self.run_cli(["use", "desktop", "ses_abc"])

        self.assertEqual(code, 0)
        self.assertFalse(self.portal.queue_path().exists())

    def test_two_chats_keep_independent_states(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data("ses_abc"))
        self.add_session(server, session_data("ses_def", title="Outro"))

        code, _, _ = self.run_cli(["use", "desktop", "ses_abc"])
        self.assertEqual(code, 0)

        with mock.patch.dict(os.environ, {"OPENCODE_SESSION_ID": "chat-2"}):
            code, _, _ = self.run_cli(["use", "desktop", "ses_def"])

        self.assertEqual(code, 0)
        self.assertEqual(self.read_state("chat-1")["sessionID"], "ses_abc")
        self.assertEqual(self.read_state("chat-2")["sessionID"], "ses_def")
        self.assertEqual(self.read_state("chat-2")["title"], "Outro")

    def test_missing_chat_id_exits_2_without_http(self):
        server = self.start()
        self.connect(server)
        self.add_session(server, session_data())

        with mock.patch.dict(os.environ):
            os.environ.pop("OPENCODE_SESSION_ID", None)
            code, out, _ = self.run_cli(["use", "desktop", "ses_abc", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])
        self.assertFalse(self.state_file().exists())
