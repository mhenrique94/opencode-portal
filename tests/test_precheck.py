import json
import unittest
from contextlib import redirect_stderr
from io import StringIO

from cli_base import PortalCliTestCase, active_state, server_base
from mock_server import FIXTURE_TOKEN


def session_data(session_id="ses_abc", **extra):
    data = {
        "id": session_id,
        "title": "Parser remoto",
        "location": {"directory": "/home/u/proj"},
        "time": {"created": 1000, "updated": 2000},
        "projectID": "proj-1",
    }
    data.update(extra)
    return data


def form_data(form_id="frm_1", session_id="ses_abc"):
    return {
        "id": form_id,
        "sessionID": session_id,
        "title": "Qual abordagem?",
        "fields": [
            {
                "key": "approach",
                "type": "string",
                "title": "Abordagem",
                "options": [
                    {"value": "a", "label": "A"},
                    {"value": "b", "label": "B"},
                ],
            }
        ],
    }


def permission_data(request_id="per_1", session_id="ses_abc", required=False):
    data = {
        "id": request_id,
        "sessionID": session_id,
        "action": "bash",
        "resources": ["echo teste"],
        "metadata": {"required": required},
    }
    return data


class PrecheckTest(PortalCliTestCase):
    def connect(self, server, **extra):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )
        state = active_state(server, **extra)
        self.portal.state_write(state)
        return state

    def add_empty_precheck(self, server, session_id="ses_abc", children=None):
        server.add_route(
            "GET",
            "/api/session",
            lambda handler, body: (200, {"data": children or [], "cursor": {}}),
        )
        server.add_route(
            "GET",
            f"/api/session/{session_id}/permission",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            f"/api/session/{session_id}/form",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {"location": {"directory": "/home/u/proj"}, "data": []},
            ),
        )
        server.add_route(
            "GET",
            f"/api/session/{session_id}",
            lambda handler, body: (200, {"data": session_data(session_id)}),
        )

    def run_precheck(self, state, **kwargs):
        stderr = StringIO()
        with redirect_stderr(stderr):
            error = None
            try:
                self.portal.precheck_session(state, **kwargs)
            except self.portal.PortalError as caught:
                error = caught
        return error, stderr.getvalue()

    def test_form_on_active_session_raises_question(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
            lambda handler, body: (200, {"data": [form_data()]}),
        )

        error, _ = self.run_precheck(state)

        self.assertIsNotNone(error)
        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["source"], "precheck")
        self.assertEqual(error.details["form"]["id"], "frm_1")
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/prompt"), server.requests
        )
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_permission_on_active_session_raises_permission_required(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_data(required=True)]},
            ),
        )

        error, _ = self.run_precheck(state)

        self.assertIsNotNone(error)
        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(error.details["source"], "precheck")
        self.assertEqual(error.details["permission"]["id"], "per_1")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_required_permission_is_not_auto_approved(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_data(required=True)]},
            ),
        )
        server.add_route(
            "POST",
            "/api/session/ses_abc/permission/per_1/reply",
            lambda handler, body: (204, None),
        )

        error, _ = self.run_precheck(state, auto=True)

        self.assertEqual(error.kind, "permission_required")
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/permission/per_1/reply"),
            server.requests,
        )

    def test_ask_mode_reports_non_required_permission_without_reply(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_data(required=False)]},
            ),
        )
        server.add_route(
            "POST",
            "/api/session/ses_abc/permission/per_1/reply",
            lambda handler, body: (204, None),
        )

        error, _ = self.run_precheck(state, auto=False)

        self.assertEqual(error.kind, "permission_required")
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/permission/per_1/reply"),
            server.requests,
        )

    def test_auto_approves_non_required_permission(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (
                200,
                {"data": [permission_data(required=False)]},
            ),
        )
        server.add_route(
            "POST",
            "/api/session/ses_abc/permission/per_1/reply",
            lambda handler, body: (204, None),
        )

        error, _ = self.run_precheck(state, auto=True)

        self.assertIsNone(error)
        self.assertIn(
            ("POST", "/api/session/ses_abc/permission/per_1/reply"),
            server.requests,
        )

    def test_child_form_is_detected(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server, children=[{"id": "ses_child"}])
        server.add_route(
            "GET",
            "/api/session/ses_child/permission",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_child/form",
            lambda handler, body: (
                200,
                {"data": [form_data("frm_child", "ses_child")]},
            ),
        )

        error, _ = self.run_precheck(state)

        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["form"]["id"], "frm_child")
        self.assertEqual(error.details["form"]["sessionID"], "ses_child")

    def test_child_permission_is_detected(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server, children=[{"id": "ses_child"}])
        server.add_route(
            "GET",
            "/api/session/ses_child/permission",
            lambda handler, body: (
                200,
                {
                    "data": [
                        permission_data("per_child", "ses_child", required=True)
                    ]
                },
            ),
        )
        server.add_route(
            "GET",
            "/api/session/ses_child/form",
            lambda handler, body: (200, {"data": []}),
        )

        error, _ = self.run_precheck(state)

        self.assertEqual(error.kind, "permission_required")
        self.assertEqual(error.details["permission"]["id"], "per_child")
        self.assertEqual(error.details["permission"]["sessionID"], "ses_child")
        self.assertFalse(
            [request for request in server.requests if request[0] == "POST"]
        )

    def test_global_form_is_detected(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [form_data("frm_global", "ses_global")],
                },
            ),
        )

        error, _ = self.run_precheck(state)

        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["form"]["id"], "frm_global")

    def test_busy_session_blocks(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (
                200,
                {
                    "data": session_data(
                        time={"created": 1000, "busy": 3000}
                    )
                },
            ),
        )

        error, _ = self.run_precheck(state)

        self.assertEqual(error.kind, "busy")
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/prompt"), server.requests
        )

    def test_busy_after_idle_is_not_busy(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (
                200,
                {
                    "data": session_data(
                        time={"created": 1000, "busy": 2000, "idle": 3000}
                    )
                },
            ),
        )

        error, _ = self.run_precheck(state)

        self.assertIsNone(error)

    def test_missing_child_endpoint_warns_and_checks_active_session(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session",
            lambda handler, body: (404, {"message": "not found"}),
        )

        error, stderr = self.run_precheck(state)

        self.assertIsNone(error)
        self.assertIn("filhas", stderr)

    def test_missing_active_session_is_not_found(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
            lambda handler, body: (404, {"message": "not found"}),
        )

        error, _ = self.run_precheck(state)

        self.assertEqual(error.kind, "session_not_found")

    def test_is_busy_semantics(self):
        self.assertTrue(self.portal.is_busy({"time": {"busy": 10}}))
        self.assertTrue(self.portal.is_busy({"time": {"busy": 10, "idle": 5}}))
        self.assertFalse(self.portal.is_busy({"time": {"busy": 10, "idle": 10}}))
        self.assertFalse(self.portal.is_busy({"time": {"busy": 5, "idle": 10}}))
        self.assertFalse(self.portal.is_busy({"time": {}}))
        self.assertFalse(self.portal.is_busy({}))


if __name__ == "__main__":
    unittest.main()
