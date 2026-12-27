import time
import unittest
from unittest import mock

from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    idle_item,
    session_item,
)


class WaitTest(TransportTestCase):
    def test_wait_sentinels_are_distinct_objects(self):
        timeout = self.portal._WAIT_TIMEOUT
        fallback = self.portal._WAIT_FALLBACK
        self.assertIsNot(timeout, fallback)
        self.assertNotIsInstance(timeout, str)
        self.assertNotIsInstance(fallback, str)

    def test_wait_204_with_new_idle_returns_it(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_probes(server)
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 10))
        calls = []

        def wait(handler, body):
            calls.append(1)
            return 204, None

        self.add_wait(server, wait)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls, [1])
        self.assertEqual(
            [request for request in server.requests if request[1].endswith("/wait")],
            [("POST", "/api/experimental/session/ses_abc/wait")],
        )

    def test_wait_socket_timeout_continues_the_loop(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_probes(server)
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 10))
        calls = {"count": 0}

        def wait(handler, body):
            calls["count"] += 1
            if calls["count"] == 1:
                time.sleep(0.15)
            return 204, None

        self.add_wait(server, wait)

        with mock.patch.object(self.portal, "_TRANSPORT_TIMEOUT", 0.03):
            result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertGreaterEqual(calls["count"], 2)

    def test_wait_204_without_new_idle_does_not_conclude(self):
        server = self.start()
        state = self.connect(server)
        phase = {"count": 0}

        def wait(handler, body):
            phase["count"] += 1
            return 204, None

        def messages(request, body):
            if phase["count"] >= 2:
                return 200, {
                    "data": [idle_item("msg_idle", HOST_CLOCK + 10)],
                    "cursor": {},
                }
            return 200, {"data": [], "cursor": {}}

        self.add_wait(server, wait)
        server.add_route("GET", "/api/session/ses_abc/message", messages)
        self.add_empty_probes(server)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(phase["count"], 2)

    def test_wait_404_falls_back_to_session_polling(self):
        server = self.start()
        state = self.connect(server)
        idle_calls = {"count": 0}

        def wait(handler, body):
            return 404, {"message": "not found"}

        def messages(request, body):
            idle_calls["count"] += 1
            items = (
                [idle_item("msg_idle", HOST_CLOCK + 10)]
                if idle_calls["count"] >= 2
                else []
            )
            return 200, {"data": items, "cursor": {}}

        self.add_wait(server, wait)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (200, {"data": session_item()}),
        )
        server.add_route("GET", "/api/session/ses_abc/message", messages)
        self.add_empty_probes(server)

        result, error, stderr = self.run_wait(
            state, prompt_created_at=HOST_CLOCK
        )

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertIn("/wait", stderr)
        self.assertGreaterEqual(
            server.requests.count(("GET", "/api/session/ses_abc")), 2
        )
        self.assertEqual(
            server.requests.count(
                ("POST", "/api/experimental/session/ses_abc/wait")
            ),
            1,
        )

    def test_wait_503_falls_back_to_session_polling(self):
        server = self.start()
        state = self.connect(server)
        self.add_wait(
            server, lambda handler, body: (503, {"message": "unavailable"})
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (200, {"data": session_item()}),
        )
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 10))
        self.add_empty_probes(server)

        result, error, stderr = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertIn("/wait", stderr)

    def test_fallback_polling_waits_while_session_is_busy(self):
        server = self.start()
        state = self.connect(server)
        session_calls = {"count": 0}
        self.add_wait(
            server, lambda handler, body: (404, {"message": "not found"})
        )

        def session(request, body):
            session_calls["count"] += 1
            data = session_item()
            if session_calls["count"] == 1:
                data["time"] = {"created": 1000, "updated": 2000, "busy": 3000}
            return 200, {"data": data}

        server.add_route("GET", "/api/session/ses_abc", session)
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 10))
        self.add_empty_probes(server)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertGreaterEqual(session_calls["count"], 2)

    def test_wait_401_is_unauthorized(self):
        server = self.start()
        state = self.connect(server)
        self.add_wait(
            server, lambda handler, body: (401, {"message": "unauthorized"})
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "unauthorized")

    def test_missing_session_during_polling_is_session_not_found(self):
        server = self.start()
        state = self.connect(server)
        self.add_wait(
            server, lambda handler, body: (404, {"message": "not found"})
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (404, {"message": "not found"}),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "session_not_found")

    def test_long_task_with_repeated_wait_timeouts_delivers_text(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(
            server,
            baseline=assistant_item("msg_base", 100, text=""),
            idle=idle_item("msg_idle", HOST_CLOCK + 100),
            assistant=assistant_item("msg_final", HOST_CLOCK + 50, text="pong"),
        )
        self.add_prompt(server)
        self.add_empty_probes(server)
        calls = {"count": 0}

        def wait(handler, body):
            calls["count"] += 1
            if calls["count"] <= 3:
                time.sleep(0.08)
            return 204, None

        self.add_wait(server, wait)

        with mock.patch.object(self.portal, "_TRANSPORT_TIMEOUT", 0.02):
            result, error, stderr = self.run_send(state, "tarefa longa")

        self.assertIsNone(error)
        self.assertEqual(result["text"], "pong")
        self.assertGreaterEqual(calls["count"], 4)
        self.assertIn("processando…", stderr)
        self.assertFalse(self.portal.queue_path().exists())


if __name__ == "__main__":
    unittest.main()
