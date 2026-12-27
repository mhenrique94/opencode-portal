import json
import time
import unittest
from contextlib import redirect_stderr
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, active_state, server_base
from mock_server import FIXTURE_TOKEN

HOST_CLOCK = 1765500000000


def session_data(**extra):
    data = {
        "id": "ses_abc",
        "title": "Parser remoto",
        "location": {"directory": "/home/u/proj"},
        "time": {"created": 1000, "updated": 2000},
        "projectID": "proj-1",
    }
    data.update(extra)
    return data


def prompt_response(text, message_id="msg_canonical"):
    return {
        "data": {
            "id": message_id,
            "sessionID": "ses_abc",
            "time": {"created": HOST_CLOCK},
            "type": "user",
            "payload": {"text": text},
            "delivery": "steer",
        }
    }


class AdmissionTest(PortalCliTestCase):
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

    def add_precheck(self, server, children=None):
        server.add_route(
            "GET",
            "/api/session",
            lambda handler, body: (200, {"data": children or [], "cursor": {}}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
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
            "/api/session/ses_abc",
            lambda handler, body: (200, {"data": session_data()}),
        )

    def add_messages(self, server, baseline=None, idle=None, assistant=None):
        baseline_items = [] if baseline is None else [baseline]
        idle_items = [] if idle is None else [idle]
        if assistant is None:
            assistant_items = []
        elif isinstance(assistant, list):
            assistant_items = assistant
        else:
            assistant_items = [assistant]

        def handler(request, body):
            query = parse_qs(urlsplit(request.path).query)
            kind = (query.get("type") or [""])[0]
            limit = int((query.get("limit") or ["20"])[0])
            if kind == "idle":
                return 200, {"data": idle_items, "cursor": {}}
            if kind == "assistant":
                if limit == 1:
                    return 200, {"data": baseline_items, "cursor": {}}
                return 200, {"data": assistant_items, "cursor": {}}
            return 200, {"data": [], "cursor": {}}

        server.add_route("GET", "/api/session/ses_abc/message", handler)

    def add_prompt(self, server, status=200, payload=None):
        seen = {}

        def handler(request, body):
            seen["body"] = json.loads(body.decode("utf-8")) if body else None
            queue_path = self.portal.queue_path()
            if queue_path.exists():
                seen["queue_at_post"] = json.loads(
                    queue_path.read_text(encoding="utf-8")
                )
            else:
                seen["queue_at_post"] = None
            if status == 204:
                return 204, None
            return status, payload or prompt_response(seen["body"]["text"])

        server.add_route("POST", "/api/session/ses_abc/prompt", handler)
        return seen

    def run_admit(self, state, text, retry=False):
        stderr = StringIO()
        result = None
        error = None
        with redirect_stderr(stderr):
            try:
                result = self.portal.admit_prompt(state, text, retry=retry)
            except self.portal.PortalError as caught:
                error = caught
        return result, error, stderr.getvalue()

    def run_send(self, state, text, retry=False):
        stderr = StringIO()
        result = None
        error = None
        with redirect_stderr(stderr):
            try:
                result = self.portal.send_prompt(state, text, retry=retry)
            except self.portal.PortalError as caught:
                error = caught
        return result, error, stderr.getvalue()

    def queue_items(self):
        return json.loads(self.portal.queue_path().read_text(encoding="utf-8"))[
            "items"
        ]

    def test_empty_message_is_invalid_usage_without_network(self):
        server = self.start()
        state = self.connect(server)

        _, error, _ = self.run_admit(state, "   \n\t ")

        self.assertEqual(error.kind, "invalid_usage")
        self.assertEqual(server.requests, [])
        self.assertFalse(self.portal.queue_path().exists())

    def test_admission_writes_item_before_post_and_uses_host_clock(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        self.add_messages(
            server,
            baseline={
                "id": "msg_base",
                "type": "assistant",
                "time": {"created": 100},
                "content": [],
                "finish": "stop",
            },
        )
        seen = self.add_prompt(server)
        before = int(time.time() * 1000)

        _, error, stderr = self.run_admit(state, "olá host")

        self.assertIsNone(error)
        self.assertIn("processando…", stderr)
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["kind"], "prompt")
        self.assertEqual(item["sessionID"], "ses_abc")
        self.assertTrue(item["id"].startswith("msg_"))
        self.assertEqual(
            item["textHash"],
            self.portal._sha256_text("olá host"),
        )
        self.assertEqual(item["status"], "in_flight")
        self.assertEqual(item["baselineID"], "msg_base")
        self.assertEqual(item["promptCreatedAt"], HOST_CLOCK)
        self.assertEqual(item["startedAtMs"], HOST_CLOCK)
        self.assertIsInstance(item["localStartedAtMs"], int)
        self.assertGreaterEqual(item["localStartedAtMs"], before)
        self.assertLess(item["localStartedAtMs"], before + 10000)
        self.assertNotEqual(item["localStartedAtMs"], HOST_CLOCK)
        self.assertIsInstance(item["startedAt"], str)
        self.assertEqual(
            seen["body"],
            {"id": item["id"], "text": "olá host", "delivery": "steer"},
        )
        self.assertEqual(seen["queue_at_post"]["items"][0]["id"], item["id"])
        self.assertEqual(seen["queue_at_post"]["items"][0]["status"], "in_flight")
        self.assertNotIn("promptCreatedAt", seen["queue_at_post"]["items"][0])
        self.assertTrue(server.requests)

    def test_no_assistant_baseline_is_none(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        self.add_messages(server)
        self.add_prompt(server)

        _, error, _ = self.run_admit(state, "primeira mensagem")

        self.assertIsNone(error)
        self.assertIsNone(self.queue_items()[0]["baselineID"])

    def test_prompt_conflict_clears_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        self.add_messages(server)
        self.add_prompt(
            server,
            status=409,
            payload={"_tag": "ConflictError", "message": "conflict"},
        )

        _, error, _ = self.run_admit(state, "duplicado")

        self.assertEqual(error.kind, "prompt_conflict")
        self.assertFalse(self.portal.queue_path().exists())

    def test_retry_without_item_is_invalid_usage(self):
        server = self.start()
        state = self.connect(server)

        _, error, _ = self.run_admit(state, "retry", retry=True)

        self.assertEqual(error.kind, "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_retry_reuses_id_baseline_and_prompt_created_at(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        self.add_messages(
            server,
            baseline={
                "id": "msg_base",
                "type": "assistant",
                "time": {"created": 100},
                "content": [],
                "finish": "stop",
            },
        )
        seen = self.add_prompt(server)
        self.portal.queue_append(
            {
                "kind": "prompt",
                "id": "msg_retry",
                "sessionID": "ses_abc",
                "textHash": self.portal._sha256_text("retry"),
                "status": "in_flight",
                "baselineID": "msg_base",
                "promptCreatedAt": 400,
                "startedAtMs": 400,
                "localStartedAtMs": 450,
                "startedAt": "2026-12-13T00:00:00-03:00",
            }
        )

        _, error, _ = self.run_admit(state, "retry", retry=True)

        self.assertIsNone(error)
        item = self.queue_items()[0]
        self.assertEqual(item["id"], "msg_retry")
        self.assertEqual(item["baselineID"], "msg_base")
        self.assertEqual(item["promptCreatedAt"], 400)
        self.assertEqual(item["startedAtMs"], 400)
        self.assertEqual(seen["body"]["id"], "msg_retry")
        self.assertEqual(len(self.queue_items()), 1)

    def test_retry_without_baseline_derives_before_prompt_time(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        self.add_messages(
            server,
            assistant=[
                {
                    "id": "msg_after",
                    "type": "assistant",
                    "time": {"created": 700},
                    "content": [{"type": "text", "text": "depois"}],
                    "finish": "stop",
                },
                {
                    "id": "msg_before",
                    "type": "assistant",
                    "time": {"created": 300},
                    "content": [],
                    "finish": "stop",
                },
            ],
        )
        seen = self.add_prompt(server)
        self.portal.queue_append(
            {
                "kind": "prompt",
                "id": "msg_retry",
                "sessionID": "ses_abc",
                "textHash": self.portal._sha256_text("retry"),
                "status": "in_flight",
                "promptCreatedAt": 400,
                "startedAtMs": 400,
                "startedAt": "2026-12-13T00:00:00-03:00",
            }
        )

        _, error, _ = self.run_admit(state, "retry", retry=True)

        self.assertIsNone(error)
        item = self.queue_items()[0]
        self.assertEqual(item["id"], "msg_retry")
        self.assertEqual(item["baselineID"], "msg_before")
        self.assertEqual(item["promptCreatedAt"], 400)
        self.assertEqual(seen["body"]["id"], "msg_retry")

    def test_retry_after_session_change_is_invalid_usage(self):
        server = self.start()
        state = self.connect(server)
        self.portal.queue_append(
            {
                "kind": "prompt",
                "id": "msg_retry",
                "sessionID": "ses_outra",
                "textHash": self.portal._sha256_text("retry"),
                "status": "in_flight",
            }
        )

        _, error, _ = self.run_admit(state, "retry", retry=True)

        self.assertEqual(error.kind, "invalid_usage")
        self.assertEqual(server.requests, [])
        self.assertEqual(len(self.queue_items()), 1)

    def test_queued_send_prechecks_forms_before_enqueue(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
            lambda handler, body: (
                200,
                {
                    "data": [
                        {
                            "id": "frm_1",
                            "sessionID": "ses_abc",
                            "title": "Pergunta",
                            "fields": [],
                        }
                    ]
                },
            ),
        )
        self.portal.queue_append(
            {"kind": "prompt", "id": "msg_1", "status": "in_flight"}
        )

        _, error, _ = self.run_admit(state, "segunda")

        self.assertEqual(error.kind, "question")
        self.assertEqual(len(self.queue_items()), 1)
        self.assertEqual(self.queue_items()[0]["id"], "msg_1")
        self.assertNotIn(
            ("POST", "/api/session/ses_abc/prompt"), server.requests
        )

    def test_successful_send_removes_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck(server)
        self.add_messages(
            server,
            baseline={
                "id": "msg_base",
                "type": "assistant",
                "time": {"created": 100},
                "content": [],
                "finish": "stop",
            },
            idle={
                "id": "msg_idle",
                "type": "idle",
                "time": {"created": HOST_CLOCK + 100},
                "outcome": "succeeded",
            },
            assistant={
                "id": "msg_final",
                "type": "assistant",
                "time": {"created": HOST_CLOCK + 50},
                "content": [{"type": "text", "text": "pong"}],
                "finish": "stop",
            },
        )
        self.add_prompt(server)

        result, error, stderr = self.run_send(state, "oi")

        self.assertIsNone(error)
        self.assertEqual(result["text"], "pong")
        self.assertEqual(result["background"], [])
        self.assertIn("processando…", stderr)
        self.assertFalse(self.portal.queue_path().exists())


if __name__ == "__main__":
    unittest.main()
