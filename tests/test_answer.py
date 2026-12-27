"""Testes do comando `answer` para responder formulários pendentes."""

import json
import os
import unittest
from unittest import mock

from transport_base import TransportTestCase, child_session_item, form_item


class AnswerTest(TransportTestCase):

    def add_pending_form(self, server, form=None, session_id="ses_abc"):
        form = form or form_item(session_id=session_id)
        server.add_route(
            "GET",
            f"/api/session/{session_id}/form",
            lambda handler, body: (200, {"data": [form]}),
        )

    def test_sends_answer_to_active_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_pending_form(server)
        seen = self.add_reply(server, "/api/session/ses_abc/form/frm_1/reply")

        code, out, err = self.run_cli(
            ["answer", "frm_1", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"answer": {"approach": "a"}})

    def test_sends_answer_without_session_flag_by_discovery(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_pending_form(server)
        seen = self.add_reply(server, "/api/session/ses_abc/form/frm_1/reply")

        code, out, err = self.run_cli(
            ["answer", "frm_1", "--json"],
            stdin_text='{"approach": "b"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"answer": {"approach": "b"}})

    def test_sends_answer_to_child_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        self.add_pending_form(
            server,
            form_item("frm_child", "ses_child"),
            session_id="ses_child",
        )
        seen = self.add_reply(
            server, "/api/session/ses_child/form/frm_child/reply"
        )

        code, out, err = self.run_cli(
            ["answer", "frm_child", "--session", "ses_child", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"answer": {"approach": "a"}})

    def test_already_settled_404_and_409_exit_zero(self):
        for status in (404, 409):
            with self.subTest(status=status):
                server = self.start()
                self.connect(server)
                self.add_precheck_routes(server)
                self.add_pending_form(server)
                self.add_reply(
                    server,
                    "/api/session/ses_abc/form/frm_1/reply",
                    status=status,
                )

                code, out, err = self.run_cli(
                    ["answer", "frm_1", "--session", "ses_abc", "--json"],
                    stdin_text='{"approach": "a"}',
                )

                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out), {"ok": True, "settled": True})

    def test_invalid_json_or_empty_stdin_is_invalid_answer(self):
        for stdin_text in ("", "not-json", "[]", '"text"'):
            with self.subTest(stdin=stdin_text):
                server = self.start()
                self.connect(server)
                self.add_precheck_routes(server)

                code, out, err = self.run_cli(
                    ["answer", "frm_1", "--session", "ses_abc", "--json"],
                    stdin_text=stdin_text,
                )

                self.assertEqual(code, 2)
                self.assertEqual(
                    json.loads(out)["error"]["kind"], "invalid_answer"
                )
                self.assertFalse(
                    [
                        request
                        for request in server.requests
                        if request[0] == "POST"
                    ]
                )

    def test_host_rejected_answer_is_invalid_answer(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_pending_form(server)
        self.add_reply(
            server,
            "/api/session/ses_abc/form/frm_1/reply",
            status=400,
        )

        code, out, err = self.run_cli(
            ["answer", "frm_1", "--session", "ses_abc", "--json"],
            stdin_text='{"color": "red"}',
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_answer")

    def test_requires_active_state(self):
        server = self.start()
        self.add_instance(
            "desktop",
            f"http://127.0.0.1:{server.server_address[1]}",
            token="fixture-token",
        )

        code, out, err = self.run_cli(
            ["answer", "frm_1", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_state")
        self.assertEqual(server.requests, [])

    def test_unrelated_session_flag_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_reply(server, "/api/session/ses_other/form/frm_1/reply")

        code, out, err = self.run_cli(
            ["answer", "frm_1", "--session", "ses_other", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_form_pending_in_other_session_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        self.add_pending_form(
            server,
            form_item("frm_child", "ses_child"),
            session_id="ses_child",
        )
        self.add_reply(server, "/api/session/ses_abc/form/frm_child/reply")

        code, out, err = self.run_cli(
            ["answer", "frm_child", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_discovers_form_in_child_without_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        self.add_pending_form(
            server,
            form_item("frm_child", "ses_child"),
            session_id="ses_child",
        )
        seen = self.add_reply(
            server, "/api/session/ses_child/form/frm_child/reply"
        )

        code, out, err = self.run_cli(
            ["answer", "frm_child", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"answer": {"approach": "a"}})

    def test_missing_form_with_session_lets_host_settle(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_reply(
            server,
            "/api/session/ses_abc/form/frm_1/reply",
            status=404,
        )

        code, out, err = self.run_cli(
            ["answer", "frm_1", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": True})
        self.assertIn(
            ("POST", "/api/session/ses_abc/form/frm_1/reply"),
            server.requests,
        )

    def test_global_form_of_active_session_is_answered(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [form_item("frm_global", "ses_abc")],
                },
            ),
        )
        seen = self.add_reply(
            server, "/api/session/ses_abc/form/frm_global/reply"
        )

        code, out, err = self.run_cli(
            ["answer", "frm_global", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"answer": {"approach": "a"}})

    def test_global_form_of_child_is_rejected_for_active_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [form_item("frm_global", "ses_child")],
                },
            ),
        )
        self.add_reply(server, "/api/session/ses_abc/form/frm_global/reply")

        code, out, err = self.run_cli(
            ["answer", "frm_global", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_global_form_outside_tree_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [form_item("frm_global", "ses_out")],
                },
            ),
        )
        self.add_reply(server, "/api/session/ses_abc/form/frm_global/reply")

        code, out, err = self.run_cli(
            ["answer", "frm_global", "--session", "ses_abc", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_global_form_is_discovered_without_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [form_item("frm_global", "ses_abc")],
                },
            ),
        )
        seen = self.add_reply(
            server, "/api/session/ses_abc/form/frm_global/reply"
        )

        code, out, err = self.run_cli(
            ["answer", "frm_global", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"answer": {"approach": "a"}})

    def test_unknown_form_without_session_is_settled(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)

        code, out, err = self.run_cli(
            ["answer", "frm_missing", "--json"],
            stdin_text='{"approach": "a"}',
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": True})
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_invalid_form_id_is_rejected_before_network(self):
        for form_id in ("frm/1", "..", "frm 1", ""):
            with self.subTest(form_id=form_id):
                server = self.start()
                self.connect(server)
                self.add_precheck_routes(server)

                code, out, err = self.run_cli(
                    ["answer", form_id, "--session", "ses_abc", "--json"],
                    stdin_text='{"approach": "a"}',
                )

                self.assertEqual(code, 2)
                self.assertEqual(
                    json.loads(out)["error"]["kind"], "invalid_usage"
                )
                self.assertEqual(server.requests, [])

    def test_missing_chat_id_exits_2_without_http(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)

        with mock.patch.dict(os.environ):
            os.environ.pop("OPENCODE_SESSION_ID", None)
            code, out, _ = self.run_cli(
                ["answer", "frm_1", "--session", "ses_abc", "--json"],
                stdin_text='{"approach": "a"}',
            )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])


if __name__ == "__main__":
    unittest.main()
