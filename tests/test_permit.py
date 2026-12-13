"""Testes do comando `permit` para decidir permissões pendentes."""

import json
import unittest

from transport_base import (
    TransportTestCase,
    child_session_item,
    permission_item,
)


class PermitTest(TransportTestCase):
    def add_pending_permission(
        self, server, permission=None, session_id="ses_abc"
    ):
        permission = permission or permission_item(session_id=session_id)
        server.add_route(
            "GET",
            f"/api/session/{session_id}/permission",
            lambda handler, body: (200, {"data": [permission]}),
        )

    def test_once_decision_on_active_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_pending_permission(server)
        seen = self.add_reply(
            server, "/api/session/ses_abc/permission/per_1/reply"
        )

        code, out, err = self.run_cli(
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

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"decision": "once"})

    def test_always_with_message(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_pending_permission(server)
        seen = self.add_reply(
            server, "/api/session/ses_abc/permission/per_1/reply"
        )

        code, out, err = self.run_cli(
            [
                "permit",
                "per_1",
                "--decision",
                "always",
                "--message",
                "pode seguir",
                "--session",
                "ses_abc",
                "--json",
            ]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(
            seen["body"], {"decision": "always", "message": "pode seguir"}
        )

    def test_reject_decision_without_message(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_pending_permission(server)
        seen = self.add_reply(
            server, "/api/session/ses_abc/permission/per_1/reply"
        )

        code, out, err = self.run_cli(
            [
                "permit",
                "per_1",
                "--decision",
                "reject",
                "--session",
                "ses_abc",
                "--json",
            ]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(seen["body"], {"decision": "reject"})

    def test_already_settled_404_and_409_exit_zero(self):
        for status in (404, 409):
            with self.subTest(status=status):
                server = self.start()
                self.connect(server)
                self.add_precheck_routes(server)
                self.add_pending_permission(server)
                self.add_reply(
                    server,
                    "/api/session/ses_abc/permission/per_1/reply",
                    status=status,
                )

                code, out, err = self.run_cli(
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

                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out), {"ok": True, "settled": True})

    def test_missing_or_invalid_decision_is_usage_error(self):
        for args in (
            ["permit", "per_1", "--session", "ses_abc", "--json"],
            [
                "permit",
                "per_1",
                "--decision",
                "maybe",
                "--session",
                "ses_abc",
                "--json",
            ],
        ):
            with self.subTest(args=args):
                server = self.start()
                self.connect(server)
                self.add_precheck_routes(server)

                code, out, err = self.run_cli(args)

                self.assertEqual(code, 2)
                self.assertEqual(
                    json.loads(out)["error"]["kind"], "invalid_usage"
                )
                self.assertFalse(
                    [
                        request
                        for request in server.requests
                        if request[0] == "POST"
                    ]
                )

    def test_sends_decision_to_child_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        self.add_pending_permission(
            server,
            permission_item("per_child", "ses_child"),
            session_id="ses_child",
        )
        seen = self.add_reply(
            server, "/api/session/ses_child/permission/per_child/reply"
        )

        code, out, err = self.run_cli(
            [
                "permit",
                "per_child",
                "--decision",
                "once",
                "--session",
                "ses_child",
                "--json",
            ]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"decision": "once"})

    def test_unrelated_session_flag_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)

        code, out, err = self.run_cli(
            [
                "permit",
                "per_1",
                "--decision",
                "once",
                "--session",
                "ses_other",
                "--json",
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_discovery_without_session_flag(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (200, {"data": [permission_item()]}),
        )
        seen = self.add_reply(
            server, "/api/session/ses_abc/permission/per_1/reply"
        )

        code, out, err = self.run_cli(
            ["permit", "per_1", "--decision", "once", "--json"]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(seen["body"], {"decision": "once"})

    def test_discovers_permission_in_child_without_session(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        self.add_pending_permission(
            server,
            permission_item("per_child", "ses_child"),
            session_id="ses_child",
        )
        seen = self.add_reply(
            server, "/api/session/ses_child/permission/per_child/reply"
        )

        code, out, err = self.run_cli(
            ["permit", "per_child", "--decision", "once", "--json"]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": False})
        self.assertEqual(seen["body"], {"decision": "once"})

    def test_missing_permission_with_session_lets_host_settle(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_reply(
            server,
            "/api/session/ses_abc/permission/per_1/reply",
            status=404,
        )

        code, out, err = self.run_cli(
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

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": True})
        self.assertIn(
            ("POST", "/api/session/ses_abc/permission/per_1/reply"),
            server.requests,
        )

    def test_permission_pending_in_other_session_is_rejected(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        self.add_pending_permission(
            server,
            permission_item("per_child", "ses_child"),
            session_id="ses_child",
        )
        self.add_reply(
            server, "/api/session/ses_abc/permission/per_child/reply"
        )

        code, out, err = self.run_cli(
            [
                "permit",
                "per_child",
                "--decision",
                "once",
                "--session",
                "ses_abc",
                "--json",
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_unknown_permission_without_session_is_settled(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)

        code, out, err = self.run_cli(
            ["permit", "per_missing", "--decision", "once", "--json"]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "settled": True})
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_invalid_request_id_is_rejected_before_network(self):
        for request_id in ("per/1", "..", "per 1", ""):
            with self.subTest(request_id=request_id):
                server = self.start()
                self.connect(server)
                self.add_precheck_routes(server)

                code, out, err = self.run_cli(
                    [
                        "permit",
                        request_id,
                        "--decision",
                        "once",
                        "--session",
                        "ses_abc",
                        "--json",
                    ]
                )

                self.assertEqual(code, 2)
                self.assertEqual(
                    json.loads(out)["error"]["kind"], "invalid_usage"
                )
                self.assertEqual(server.requests, [])

    def test_requires_active_state(self):
        server = self.start()
        self.add_instance(
            "desktop",
            f"http://127.0.0.1:{server.server_address[1]}",
            token="fixture-token",
        )

        code, out, err = self.run_cli(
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

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_state")
        self.assertEqual(server.requests, [])


if __name__ == "__main__":
    unittest.main()
