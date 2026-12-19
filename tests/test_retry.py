"""Testes de retry e transições da fila (R-15)."""

import json
import threading
import time
from contextlib import redirect_stderr
from io import StringIO

from cli_base import closed_base
from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    form_item,
    idle_item,
)


class RetryTest(TransportTestCase):
    def seed_prompt(self, text="retry", status="failed", **extra):
        item = {
            "kind": "prompt",
            "id": "msg_retry",
            "sessionID": "ses_abc",
            "textHash": self.portal._sha256_text(text),
            "status": status,
            "startedAt": "2026-12-13T00:00:00-03:00",
            "baselineID": "msg_base",
            "promptCreatedAt": HOST_CLOCK,
        }
        item.update(extra)
        self.portal.queue_append(item)
        return item

    def queue_items(self):
        path = self.portal.queue_path()
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))["items"]

    def wait_until(self, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def test_retry_without_item_is_invalid_usage(self):
        server = self.start()
        self.connect(server)

        code, out, _ = self.run_cli(["send", "--retry", "--json"], "texto")

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_retry_reuses_id_and_baseline_without_recomputing(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(
            server,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[
                assistant_item(
                    "msg_answer", HOST_CLOCK + 10, text="resposta final"
                )
            ],
        )
        seen = self.add_prompt(server)
        self.seed_prompt()

        result, error, _ = self.run_send(state, "retry", retry=True)

        self.assertIsNone(error)
        self.assertEqual(result["text"], "resposta final")
        self.assertEqual(seen["body"]["id"], "msg_retry")
        self.assertFalse(self.portal.queue_path().exists())
        self.assertFalse(
            any(
                "limit=1&" in path or path.endswith("limit=1")
                for path in server.raw_paths
            )
        )

    def test_retry_preserves_null_baseline_and_returns_text(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        answer = assistant_item("msg_answer", HOST_CLOCK + 10, text="resposta produzida")
        self.add_messages(
            server,
            baseline=answer,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[answer],
        )
        self.add_prompt(server)
        self.seed_prompt(
            baselineID=None,
            promptCreatedAt=None,
        )

        result, error, _ = self.run_send(state, "retry", retry=True)

        self.assertIsNone(error)
        self.assertEqual(result["text"], "resposta produzida")
        self.assertFalse(self.portal.queue_path().exists())

    def test_question_during_turn_preserves_item_and_retry_returns_text(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/experimental/job",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/inbox",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/active",
            lambda handler, body: (200, {"data": {}}),
        )
        gate = {"posted": False, "pending": True}
        posted_ids = []

        def form_handler(handler, body):
            if gate["posted"] and gate["pending"]:
                return 200, {"data": [form_item()]}
            return 200, {"data": []}

        server.add_route("GET", "/api/session/ses_abc/form", form_handler)
        self.add_messages(
            server,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[
                assistant_item(
                    "msg_answer", HOST_CLOCK + 10, text="texto já produzido"
                )
            ],
        )

        def prompt_handler(handler, body):
            gate["posted"] = True
            payload = json.loads(body.decode("utf-8"))
            posted_ids.append(payload["id"])
            return 200, {
                "data": {
                    "id": "msg_canonical",
                    "sessionID": "ses_abc",
                    "time": {"created": HOST_CLOCK},
                    "type": "user",
                    "payload": {"text": "pergunta"},
                    "delivery": "steer",
                }
            }

        server.add_route("POST", "/api/session/ses_abc/prompt", prompt_handler)

        _, error, _ = self.run_send(state, "pergunta")

        self.assertEqual(error.kind, "question")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], posted_ids[0])
        self.assertEqual(items[0]["status"], "failed")
        self.assertEqual(items[0]["promptCreatedAt"], HOST_CLOCK)

        gate["pending"] = False
        result, retry_error, _ = self.run_send(state, "pergunta", retry=True)

        self.assertIsNone(retry_error)
        self.assertEqual(result["text"], "texto já produzido")
        self.assertEqual(
            [
                request
                for request in server.requests
                if request == ("POST", "/api/session/ses_abc/prompt")
            ],
            [
                ("POST", "/api/session/ses_abc/prompt"),
                ("POST", "/api/session/ses_abc/prompt"),
            ],
        )
        self.assertFalse(self.portal.queue_path().exists())

    def test_retry_prefers_latest_failed_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(
            server,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[
                assistant_item(
                    "msg_answer", HOST_CLOCK + 10, text="resposta final"
                )
            ],
        )
        seen = self.add_prompt(server)
        self.seed_prompt(
            id="msg_old",
            baselineID="msg_old_base",
            promptCreatedAt=HOST_CLOCK - 100,
        )
        self.seed_prompt(
            id="msg_new",
            baselineID="msg_new_base",
            promptCreatedAt=HOST_CLOCK,
        )

        result, error, _ = self.run_send(state, "retry", retry=True)

        self.assertIsNone(error)
        self.assertEqual(result["text"], "resposta final")
        self.assertEqual(seen["body"]["id"], "msg_new")
        self.assertEqual(
            [item["id"] for item in self.queue_items()], ["msg_old"]
        )

    def test_no_response_preserves_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(
            server,
            idle=idle_item(
                "msg_idle", HOST_CLOCK + 20, outcome="failed"
            ),
        )
        self.add_prompt(server)
        self.seed_prompt()

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "no_response")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")

    def test_retry_with_other_active_session_is_invalid_usage(self):
        server = self.start()
        state = self.connect(server)
        self.seed_prompt(sessionID="ses_other")

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "invalid_usage")
        self.assertEqual(server.requests, [])
        self.assertEqual(len(self.queue_items()), 1)

    def test_retry_waits_for_other_in_flight_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(
            server,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[
                assistant_item(
                    "msg_answer", HOST_CLOCK + 10, text="resposta final"
                )
            ],
        )
        seen = self.add_prompt(server)
        self.seed_prompt()
        self.portal.queue_append(
            {
                "kind": "prompt",
                "id": "msg_other",
                "sessionID": "ses_abc",
                "textHash": self.portal._sha256_text("other"),
                "status": "in_flight",
                "startedAt": "2026-12-13T00:00:00-03:00",
            }
        )
        results = {}
        sink = StringIO()

        def worker():
            try:
                result = self.portal.send_prompt(state, "retry", retry=True)
                error = None
            except self.portal.PortalError as caught:
                result, error = None, caught
            results["retry"] = (result, error)

        thread = threading.Thread(target=worker, daemon=True)
        try:
            with redirect_stderr(sink):
                thread.start()
                self.assertTrue(
                    self.wait_until(lambda: "na fila…" in sink.getvalue())
                )
                self.assertNotIn(
                    ("POST", "/api/session/ses_abc/prompt"), server.requests
                )
                self.portal.queue_remove("msg_other")
                thread.join(10)
        finally:
            thread.join(5)

        result, error = results["retry"]
        self.assertIsNone(error)
        self.assertEqual(result["text"], "resposta final")
        self.assertEqual(seen["body"]["id"], "msg_retry")
        self.assertIn("na fila…", sink.getvalue())

    def test_prompt_conflict_clears_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)
        self.add_prompt(
            server,
            status=409,
            payload={"message": "conflict"},
        )
        self.seed_prompt()

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "prompt_conflict")
        self.assertFalse(self.portal.queue_path().exists())

    def test_offline_preserves_item(self):
        server = self.start()
        state = self.connect(server)
        self.seed_prompt()
        self.add_instance("desktop", closed_base())

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "offline")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "msg_retry")
        self.assertEqual(items[0]["status"], "failed")

    def test_session_not_found_preserves_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (404, {"message": "not found"}),
        )
        self.seed_prompt()

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "session_not_found")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")

    def test_unauthorized_preserves_item_and_token(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)
        self.add_prompt(
            server,
            status=401,
            payload={"message": "unauthorized"},
        )
        self.seed_prompt()

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "unauthorized")
        self.assertTrue(self.token_path().exists())
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")

    def test_timeout_preserves_item(self):
        self.patch_portal("_TRANSPORT_TIMEOUT", 0.2)
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)

        def slow_prompt(handler, body):
            time.sleep(0.6)
            return 200, {"data": {}}

        server.add_route("POST", "/api/session/ses_abc/prompt", slow_prompt)
        self.seed_prompt()

        _, error, _ = self.run_send(state, "retry", retry=True)

        self.assertEqual(error.kind, "timeout")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")
