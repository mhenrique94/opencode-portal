"""Testes do comando remoto `command` (R-16)."""

import json
import threading
import time
from contextlib import redirect_stderr
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    idle_item,
    session_item,
)


class CommandTest(TransportTestCase):
    def add_command_messages(self, server, answer="feito"):
        def handler(request, body):
            query = parse_qs(urlsplit(request.path).query)
            kind = (query.get("type") or [""])[0]
            limit = int((query.get("limit") or ["20"])[0])
            if kind == "idle":
                if limit == 1:
                    return 200, {
                        "data": [idle_item("msg_idle_old", HOST_CLOCK - 100)],
                        "cursor": {},
                    }
                return 200, {
                    "data": [
                        idle_item("msg_idle_new", HOST_CLOCK + 10),
                        idle_item("msg_idle_old", HOST_CLOCK - 100),
                    ],
                    "cursor": {},
                }
            if kind == "assistant":
                if limit == 1:
                    return 200, {
                        "data": [
                            assistant_item(
                                "msg_base", HOST_CLOCK - 90, text="antigo"
                            )
                        ],
                        "cursor": {},
                    }
                return 200, {
                    "data": [
                        assistant_item("msg_answer", HOST_CLOCK + 10, text=answer),
                        assistant_item(
                            "msg_base", HOST_CLOCK - 90, text="antigo"
                        ),
                    ],
                    "cursor": {},
                }
            return 200, {"data": [], "cursor": {}}

        server.add_route("GET", "/api/session/ses_abc/message", handler)

    def add_command(self, server, status=204, payload=None):
        seen = {}

        def handler(request, body):
            seen["body"] = json.loads(body.decode("utf-8")) if body else None
            path = self.portal.queue_path()
            if path.exists():
                seen["queue_at_post"] = json.loads(
                    path.read_text(encoding="utf-8")
                )
            else:
                seen["queue_at_post"] = None
            return status, payload

        server.add_route("POST", "/api/session/ses_abc/command", handler)
        return seen

    def queue_items(self):
        path = self.portal.queue_path()
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))["items"]

    def test_command_posts_name_args_and_returns_text(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_command_messages(server)
        seen = self.add_command(server)

        code, out, err = self.run_cli(
            ["command", "implement", "a", "b", "--json"]
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"ok": True, "text": "feito"})
        self.assertEqual(seen["body"], {"name": "implement", "text": "a b"})
        item = seen["queue_at_post"]["items"][0]
        self.assertEqual(item["kind"], "command")
        self.assertEqual(item["baselineIdleID"], "msg_idle_old")
        self.assertEqual(item["baselineID"], "msg_base")
        self.assertNotIn("id", seen["body"])
        self.assertFalse(self.portal.queue_path().exists())

    def test_command_rejects_leading_slash_without_http(self):
        server = self.start()
        self.connect(server)

        code, out, _ = self.run_cli(["command", "/implement", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_command_not_found_mentions_natural_prompt(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_command_messages(server)
        self.add_command(
            server,
            status=404,
            payload={"_tag": "CommandNotFoundError", "message": "not found"},
        )

        code, out, _ = self.run_cli(["command", "missing", "--json"])

        self.assertEqual(code, 4)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "command_not_found")
        self.assertIn("prompt natural", error["message"])
        self.assertFalse(self.portal.queue_path().exists())

    def test_command_timeout_warns_and_keeps_item(self):
        self.patch_portal("_TRANSPORT_TIMEOUT", 0.2)
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_command_messages(server)

        def slow_command(request, body):
            time.sleep(0.6)
            return 204, None

        server.add_route(
            "POST", "/api/session/ses_abc/command", slow_command
        )

        code, out, _ = self.run_cli(["command", "implement", "--json"])

        self.assertEqual(code, 5)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "timeout")
        self.assertIn("pode ter sido executado", error["message"])
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")
        self.assertEqual(
            [request for request in server.requests if request[0] == "POST"],
            [("POST", "/api/session/ses_abc/command")],
        )

    def test_command_timeout_in_wait_warns_after_post(self):
        self.patch_portal("_TRANSPORT_TIMEOUT", 0.2)
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)

        def handler(request, body):
            query = parse_qs(urlsplit(request.path).query)
            kind = (query.get("type") or [""])[0]
            limit = int((query.get("limit") or ["20"])[0])
            if kind == "idle":
                if limit == 1:
                    return 200, {
                        "data": [idle_item("msg_idle_old", HOST_CLOCK - 100)],
                        "cursor": {},
                    }
                time.sleep(0.6)
                return 200, {
                    "data": [idle_item("msg_idle_new", HOST_CLOCK + 10)],
                    "cursor": {},
                }
            if kind == "assistant":
                return 200, {
                    "data": [
                        assistant_item(
                            "msg_base", HOST_CLOCK - 90, text="antigo"
                        )
                    ],
                    "cursor": {},
                }
            return 200, {"data": [], "cursor": {}}

        server.add_route("GET", "/api/session/ses_abc/message", handler)
        self.add_command(server)

        code, out, _ = self.run_cli(["command", "implement", "--json"])

        self.assertEqual(code, 5)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "timeout")
        self.assertIn("pode ter sido executado", error["message"])
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")
        self.assertEqual(
            [
                request
                for request in server.requests
                if request == ("POST", "/api/session/ses_abc/command")
            ],
            [("POST", "/api/session/ses_abc/command")],
        )

    def test_queued_command_is_discarded_by_use(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        server.add_route(
            "GET",
            "/api/session/ses_other",
            lambda handler, body: (
                200,
                {"data": session_item(id="ses_other", title="Outra")},
            ),
        )
        self.portal.queue_append(
            {
                "kind": "prompt",
                "id": "msg_first",
                "sessionID": "ses_abc",
                "textHash": self.portal._sha256_text("first"),
                "status": "in_flight",
                "startedAt": "2026-12-13T00:00:00-03:00",
            }
        )
        results = {}

        def worker():
            sink = StringIO()
            with redirect_stderr(sink):
                try:
                    result = self.portal.send_command(
                        state, "implement", "tarefa"
                    )
                    error = None
                except self.portal.PortalError as caught:
                    result, error = None, caught
            results["command"] = (result, error)

        thread = threading.Thread(target=worker, daemon=True)
        try:
            thread.start()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and len(self.queue_items()) != 2:
                time.sleep(0.01)
            self.assertEqual(len(self.queue_items()), 2)
            self.portal.use_session("desktop", "ses_other")
            thread.join(10)
        finally:
            thread.join(5)

        result, error = results["command"]
        self.assertIsNone(result)
        self.assertEqual(error.kind, "state_changed")
        self.assertEqual(self.portal.state_load()["sessionID"], "ses_other")
        self.assertFalse(self.portal.queue_path().exists())
        self.assertEqual(
            [request for request in server.requests if request[0] == "POST"],
            [],
        )

    def test_queued_command_is_discarded_by_off(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.portal.queue_append(
            {
                "kind": "prompt",
                "id": "msg_first",
                "sessionID": "ses_abc",
                "textHash": self.portal._sha256_text("first"),
                "status": "in_flight",
                "startedAt": "2026-12-13T00:00:00-03:00",
            }
        )
        results = {}

        def worker():
            sink = StringIO()
            with redirect_stderr(sink):
                try:
                    result = self.portal.send_command(
                        state, "implement", "tarefa"
                    )
                    error = None
                except self.portal.PortalError as caught:
                    result, error = None, caught
            results["command"] = (result, error)

        thread = threading.Thread(target=worker, daemon=True)
        try:
            thread.start()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and len(self.queue_items()) != 2:
                time.sleep(0.01)
            self.assertEqual(len(self.queue_items()), 2)
            code, out, _ = self.run_cli(["off", "--json"])
            self.assertEqual(code, 0, out)
            thread.join(10)
        finally:
            thread.join(5)

        result, error = results["command"]
        self.assertIsNone(result)
        self.assertIn(error.kind, ("not_connected", "state_changed"))
        self.assertEqual(
            [request for request in server.requests if request[0] == "POST"],
            [],
        )
        self.assertFalse(self.portal.queue_path().exists())
        self.assertFalse(self.portal.state_path().exists())
