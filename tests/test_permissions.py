"""Testes de detecção, auto-aprovação e reporte de permissões."""

import unittest

from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    child_session_item,
    idle_item,
    permission_item,
)


class PermissionsTest(TransportTestCase):
    def run_precheck(self, state, **kwargs):
        return self._run(self.portal.precheck_session, state, **kwargs)

    def test_auto_approves_with_request_session_id(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server, children=[child_session_item()])
        server.add_route(
            "GET",
            "/api/session/ses_child/permission",
            lambda handler, body: (
                200,
                {
                    "data": [
                        permission_item("per_child", "ses_child", required=False)
                    ]
                },
            ),
        )
        server.add_route(
            "GET",
            "/api/session/ses_child/form",
            lambda handler, body: (200, {"data": []}),
        )
        seen = self.add_reply(
            server, "/api/session/ses_child/permission/per_child/reply"
        )

        result, error, _ = self.run_precheck(state)

        self.assertIsNone(error)
        self.assertEqual(seen["body"], {"decision": "once"})
        self.assertIn(
            ("POST", "/api/session/ses_child/permission/per_child/reply"),
            server.requests,
        )

    def test_required_permission_is_not_auto_approved(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_item(required=True)]},
            ),
        )
        self.add_reply(server, "/api/session/ses_abc/permission/per_1/reply")

        result, error, _ = self.run_precheck(state, auto=True)

        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(
            error.details["permission"],
            {
                "id": "per_1",
                "sessionID": "ses_abc",
                "action": "bash",
                "resources": ["echo teste"],
            },
        )
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/permission/per_1/reply"),
            server.requests,
        )

    def test_ask_mode_reports_without_reply(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_item(required=False)]},
            ),
        )
        self.add_reply(server, "/api/session/ses_abc/permission/per_1/reply")

        result, error, _ = self.run_precheck(state, auto=False)

        self.assertEqual(error.kind, "permission_required")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_auto_reply_404_is_ignored(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_item(required=False)]},
            ),
        )
        self.add_reply(
            server,
            "/api/session/ses_abc/permission/per_1/reply",
            status=404,
        )

        result, error, _ = self.run_precheck(state)

        self.assertIsNone(error)

    def test_handle_permissions_uses_turn_source(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_item(required=True)]},
            ),
        )

        result, error, _ = self._run(
            self.portal.handle_permissions,
            state,
            ["ses_abc"],
            True,
            source="turn",
        )

        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(error.details["source"], "turn")

    def test_wait_reports_turn_permission_and_keeps_queue(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_wait(server, lambda handler, body: (204, None))
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_item(required=True)]},
            ),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(error.details["source"], "turn")
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/permission/per_1/reply"),
            server.requests,
        )

    def test_wait_auto_approves_non_required_permission(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_wait(server, lambda handler, body: (204, None))
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 10))
        calls = {"count": 0}

        def permissions(request, body):
            calls["count"] += 1
            if calls["count"] == 1:
                return 200, {"data": [permission_item(required=False)]}
            return 200, {"data": []}

        server.add_route("GET", "/api/session/ses_abc/permission", permissions)
        seen = self.add_reply(
            server, "/api/session/ses_abc/permission/per_1/reply"
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(seen["body"], {"decision": "once"})
        self.assertEqual(calls["count"], 1)

    def test_running_subagent_does_not_hide_pending_permission(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_wait(server, lambda handler, body: (204, None))
        server.add_route(
            "GET",
            "/api/experimental/job",
            lambda handler, body: (
                200,
                {
                    "data": [
                        {
                            "kind": "subagent",
                            "id": "job_sub",
                            "sessionID": "ses_abc",
                            "status": "running",
                            "time": {"started": HOST_CLOCK + 10},
                            "childSessionID": "ses_child",
                        }
                    ]
                },
            ),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_item(required=True)]},
            ),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(error.details["source"], "turn")

    def test_send_prompt_preserves_queue_on_turn_permission(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_messages(
            server, baseline=assistant_item("msg_base", 100, text="")
        )
        self.add_prompt(server)
        self.add_wait(server, lambda handler, body: (204, None))
        calls = {"count": 0}

        def permissions(request, body):
            calls["count"] += 1
            if calls["count"] == 1:
                return 200, {"data": []}
            return 200, {"data": [permission_item(required=True)]}

        server.add_route(
            "GET", "/api/session/ses_abc/permission", permissions
        )

        result, error, _ = self.run_send(state, "permissão no turno")

        self.assertIsNone(result)
        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(error.details["source"], "turn")
        items = self.portal.queue_load()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "in_flight")


if __name__ == "__main__":
    unittest.main()
