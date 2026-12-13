import unittest

from cli_base import PortalCliTestCase, active_state, server_base
from mock_server import FIXTURE_TOKEN


def idle(message_id, created, outcome="succeeded", error=None):
    data = {
        "id": message_id,
        "type": "idle",
        "time": {"created": created},
        "outcome": outcome,
    }
    if error is not None:
        data["error"] = error
    return data


class IdleTest(PortalCliTestCase):
    def connect(self, server):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )
        self.portal.state_write(active_state(server))

    def add_idles(self, server, items):
        server.add_route(
            "GET",
            "/api/session/ses_abc/message",
            lambda handler, body: (200, {"data": items, "cursor": {}}),
        )

    def run_idle(self, **kwargs):
        error = None
        result = None
        try:
            result = self.portal.idle_message("ses_abc", **kwargs)
        except self.portal.PortalError as caught:
            error = caught
        return result, error

    def test_new_succeeded_idle_by_host_time(self):
        server = self.start()
        self.connect(server)
        self.add_idles(
            server,
            [
                idle("msg_new", 300),
                idle("msg_old", 100),
            ],
        )

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(error)
        self.assertEqual(result["id"], "msg_new")
        self.assertIn(("GET", "/api/session/ses_abc/message"), server.requests)

    def test_old_idle_is_ignored(self):
        server = self.start()
        self.connect(server)
        self.add_idles(server, [idle("msg_old", 100)])

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(error)
        self.assertIsNone(result)

    def test_baseline_idle_id_ignores_same_id(self):
        server = self.start()
        self.connect(server)
        self.add_idles(
            server,
            [
                idle("msg_new", 300),
                idle("msg_old", 200),
            ],
        )

        result, error = self.run_idle(baseline_idle_id="msg_old")

        self.assertIsNone(error)
        self.assertEqual(result["id"], "msg_new")

    def test_baseline_idle_id_only_same_returns_none(self):
        server = self.start()
        self.connect(server)
        self.add_idles(server, [idle("msg_old", 200)])

        result, error = self.run_idle(baseline_idle_id="msg_old")

        self.assertIsNone(error)
        self.assertIsNone(result)

    def test_both_filters_must_match(self):
        server = self.start()
        self.connect(server)
        self.add_idles(server, [idle("msg_old_id", 100)])

        result, error = self.run_idle(
            prompt_created_at=200, baseline_idle_id="msg_other"
        )

        self.assertIsNone(error)
        self.assertIsNone(result)

    def test_failed_idle_with_error_is_remote_error(self):
        server = self.start()
        self.connect(server)
        self.add_idles(
            server,
            [
                idle(
                    "msg_failed",
                    300,
                    outcome="failed",
                    error={"type": "provider", "message": "boom"},
                )
            ],
        )

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "remote_error")
        self.assertIn("boom", error.message)

    def test_failed_idle_without_error_is_no_response(self):
        server = self.start()
        self.connect(server)
        self.add_idles(server, [idle("msg_failed", 300, outcome="failed")])

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "no_response")

    def test_interrupted_idle_is_remote_error(self):
        server = self.start()
        self.connect(server)
        self.add_idles(
            server,
            [
                idle(
                    "msg_interrupted",
                    300,
                    outcome="interrupted",
                    error={"message": "interrompido"},
                )
            ],
        )

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "remote_error")
        self.assertIn("interrompido", error.message)

    def test_missing_outcome_is_remote_error(self):
        server = self.start()
        self.connect(server)
        self.add_idles(
            server,
            [{"id": "msg_idle", "type": "idle", "time": {"created": 300}}],
        )

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "remote_error")

    def test_missing_session_is_not_found(self):
        server = self.start()
        self.connect(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/message",
            lambda handler, body: (404, {"message": "not found"}),
        )

        result, error = self.run_idle(prompt_created_at=200)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "session_not_found")


if __name__ == "__main__":
    unittest.main()
