"""Testes da fila FIFO e das mudanças de estado (R-15)."""

import json
import threading
import time
from contextlib import redirect_stderr
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cli_base import active_state, closed_base
from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    idle_item,
    session_item,
)


class Sink:
    def __init__(self):
        self.parts = []

    def write(self, text):
        self.parts.append(text)

    def flush(self):
        pass

    def text(self):
        return "".join(self.parts)


class QueueTest(TransportTestCase):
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

    def prompt_response(self, message_id, created):
        return {
            "data": {
                "id": message_id,
                "sessionID": "ses_abc",
                "time": {"created": created},
                "type": "user",
                "payload": {"text": "prompt"},
                "delivery": "steer",
            }
        }

    def start_send(self, state, text, results):
        def worker():
            try:
                result = self.portal.send_prompt(state, text)
                error = None
            except self.portal.PortalError as caught:
                result, error = None, caught
            results[text] = (result, error)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    def add_message_routes(self, server, flags):
        def handler(request, body):
            query = parse_qs(urlsplit(request.path).query)
            kind = (query.get("type") or [""])[0]
            limit = int((query.get("limit") or ["20"])[0])
            if kind == "idle":
                data = [idle_item("msg_idle_1", HOST_CLOCK + 10)]
                if flags["second"]:
                    data.insert(0, idle_item("msg_idle_2", HOST_CLOCK + 1010))
                return 200, {"data": data, "cursor": {}}
            if kind == "assistant":
                if limit == 1:
                    return 200, {
                        "data": [
                            assistant_item("msg_base", HOST_CLOCK - 100)
                        ],
                        "cursor": {},
                    }
                data = [
                    assistant_item(
                        "msg_answer_1", HOST_CLOCK + 10, text="resposta 1"
                    )
                ]
                if flags["second"]:
                    data.insert(
                        0,
                        assistant_item(
                            "msg_answer_2",
                            HOST_CLOCK + 1010,
                            text="resposta 2",
                        ),
                    )
                return 200, {"data": data, "cursor": {}}
            return 200, {"data": [], "cursor": {}}

        server.add_route("GET", "/api/session/ses_abc/message", handler)

    def test_second_send_waits_and_receives_its_own_text(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        flags = {"second": False}
        self.add_message_routes(server, flags)
        first_reached = threading.Event()
        release = threading.Event()
        posted = []

        def prompt_handler(handler, body):
            payload = json.loads(body.decode("utf-8"))
            posted.append(payload["text"])
            if payload["text"] == "first":
                first_reached.set()
                release.wait(5)
                return 200, self.prompt_response("msg_first", HOST_CLOCK)
            flags["second"] = True
            return 200, self.prompt_response(
                "msg_second", HOST_CLOCK + 1000
            )

        server.add_route("POST", "/api/session/ses_abc/prompt", prompt_handler)
        results = {}
        sink = Sink()
        first = second = None
        with redirect_stderr(sink):
            try:
                first = self.start_send(state, "first", results)
                self.assertTrue(
                    first_reached.wait(5), "primeiro send não chegou ao POST"
                )
                second = self.start_send(state, "second", results)
                self.assertTrue(
                    self.wait_until(lambda: len(self.queue_items()) == 2),
                    "segundo send não entrou na fila",
                )
                items = self.queue_items()
                self.assertEqual(
                    [item["status"] for item in items],
                    ["in_flight", "queued"],
                )
                self.assertEqual(posted, ["first"])
                self.assertIsNone(results.get("second"))
                self.assertTrue(
                    self.wait_until(lambda: "na fila…" in sink.text())
                )
                release.set()
                first.join(10)
                second.join(10)
            finally:
                release.set()
                for thread in (first, second):
                    if thread is not None:
                        thread.join(5)

        first_result, first_error = results["first"]
        self.assertIsNone(first_error)
        self.assertEqual(first_result["text"], "resposta 1")
        second_result, second_error = results["second"]
        self.assertIsNone(second_error)
        self.assertEqual(second_result["text"], "resposta 2")
        self.assertEqual(posted, ["first", "second"])
        self.assertEqual(self.queue_items(), [])

    def test_state_change_before_enqueue_does_not_create_ghost_item(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        original = self.portal.precheck_session

        def racing(state_arg, *args, **kwargs):
            result = original(state_arg, *args, **kwargs)
            self.portal.state_write(active_state(server, sessionID="ses_other"))
            self.portal.queue_clear()
            return result

        with mock.patch.object(
            self.portal, "precheck_session", side_effect=racing
        ):
            result, error, _ = self.run_send(state, "texto")

        self.assertIsNone(result)
        self.assertEqual(error.kind, "state_changed")
        self.assertFalse(self.portal.queue_path().exists())
        self.assertEqual(self.portal.state_load()["sessionID"], "ses_other")

    def test_session_item_is_not_an_active_queue_item(self):
        server = self.start()
        state = self.connect(server)
        self.portal.queue_append(
            {
                "kind": "session",
                "id": "ses_new",
                "status": "in_flight",
                "startedAt": "2026-12-13T00:00:00-03:00",
            }
        )

        self.assertFalse(self.portal._queue_has_active())
        status = self.portal._queue_add_item(
            state, "prompt", "msg_next", self.portal._sha256_text("next")
        )
        self.assertEqual(status, "in_flight")

    def test_queued_item_preserved_when_turn_precheck_fails_offline(self):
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
        thread = None
        with redirect_stderr(Sink()):
            try:
                thread = self.start_send(state, "second", results)
                self.assertTrue(
                    self.wait_until(lambda: len(self.queue_items()) == 2)
                )
                self.add_instance("desktop", closed_base())
                self.portal.queue_remove("msg_first")
                thread.join(10)
            finally:
                if thread is not None:
                    thread.join(5)

        _, error = results["second"]
        self.assertEqual(error.kind, "offline")
        items = self.queue_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "failed")

    def test_off_responds_fast_during_in_flight_send(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)
        first_reached = threading.Event()
        release = threading.Event()

        def prompt_handler(handler, body):
            first_reached.set()
            release.wait(5)
            return 200, self.prompt_response("msg_first", HOST_CLOCK)

        server.add_route("POST", "/api/session/ses_abc/prompt", prompt_handler)
        results = {}
        thread = None
        with redirect_stderr(Sink()):
            try:
                thread = self.start_send(state, "first", results)
                self.assertTrue(first_reached.wait(5))
                started = time.monotonic()
                code, out, _ = self.run_cli(["off", "--json"])
                elapsed = time.monotonic() - started
                self.assertEqual(code, 0, out)
                self.assertLess(elapsed, 3)
                self.assertFalse(self.portal.queue_path().exists())
                self.assertFalse(self.portal.state_path().exists())
            finally:
                release.set()
                if thread is not None:
                    thread.join(5)

        _, error = results["first"]
        self.assertIn(error.kind, ("not_connected", "state_changed"))
        self.assertFalse(self.portal.queue_path().exists())
        self.assertFalse(self.portal.state_path().exists())

    def test_use_during_in_flight_send_raises_state_changed(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)
        server.add_route(
            "GET",
            "/api/session/ses_other",
            lambda handler, body: (
                200,
                {"data": session_item(id="ses_other", title="Outra")},
            ),
        )
        first_reached = threading.Event()
        release = threading.Event()

        def prompt_handler(handler, body):
            first_reached.set()
            release.wait(5)
            return 200, self.prompt_response("msg_first", HOST_CLOCK)

        server.add_route("POST", "/api/session/ses_abc/prompt", prompt_handler)
        results = {}
        thread = None
        with redirect_stderr(Sink()):
            try:
                thread = self.start_send(state, "first", results)
                self.assertTrue(first_reached.wait(5))
                self.portal.use_session("desktop", "ses_other")
            finally:
                release.set()
                if thread is not None:
                    thread.join(5)

        _, error = results["first"]
        self.assertEqual(error.kind, "state_changed")
        self.assertEqual(self.portal.state_load()["sessionID"], "ses_other")
        self.assertFalse(self.portal.queue_path().exists())

    def test_queued_item_is_dropped_when_precheck_finds_pending(self):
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
        forms = {"pending": False}

        def form_handler(handler, body):
            if forms["pending"]:
                return 200, {"data": [{"id": "frm_1", "sessionID": "ses_abc"}]}
            return 200, {"data": []}

        server.add_route("GET", "/api/session/ses_abc/form", form_handler)
        results = {}
        thread = None
        with redirect_stderr(Sink()):
            try:
                thread = self.start_send(state, "second", results)
                self.assertTrue(
                    self.wait_until(lambda: len(self.queue_items()) == 2)
                )
                forms["pending"] = True
                self.portal.queue_remove("msg_first")
                thread.join(10)
            finally:
                if thread is not None:
                    thread.join(5)

        _, error = results["second"]
        self.assertEqual(error.kind, "question")
        self.assertEqual(self.queue_items(), [])

    def test_queued_item_is_dropped_when_precheck_finds_busy(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        busy = {"value": False}

        def session_handler(handler, body):
            item = session_item()
            if busy["value"]:
                item["time"] = {"created": 1000, "updated": 2000, "busy": 3000}
            return 200, {"data": item}

        server.add_route("GET", "/api/session/ses_abc", session_handler)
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
        thread = None
        with redirect_stderr(Sink()):
            try:
                thread = self.start_send(state, "second", results)
                self.assertTrue(self.wait_until(lambda: len(self.queue_items()) == 2))
                busy["value"] = True
                self.portal.queue_remove("msg_first")
                thread.join(10)
            finally:
                if thread is not None:
                    thread.join(5)

        _, error = results["second"]
        self.assertEqual(error.kind, "busy")
        self.assertEqual(self.queue_items(), [])

    def test_off_discards_queued_item_without_sending_it(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_messages(server)
        first_reached = threading.Event()
        release = threading.Event()
        posted = []

        def prompt_handler(handler, body):
            payload = json.loads(body.decode("utf-8"))
            posted.append(payload["text"])
            if payload["text"] == "first":
                first_reached.set()
                release.wait(5)
            return 200, self.prompt_response("msg_first", HOST_CLOCK)

        server.add_route("POST", "/api/session/ses_abc/prompt", prompt_handler)
        results = {}
        first = second = None
        with redirect_stderr(Sink()):
            try:
                first = self.start_send(state, "first", results)
                self.assertTrue(first_reached.wait(5))
                second = self.start_send(state, "second", results)
                self.assertTrue(
                    self.wait_until(lambda: len(self.queue_items()) == 2)
                )
                code, out, _ = self.run_cli(["off", "--json"])
                self.assertEqual(code, 0, out)
            finally:
                release.set()
                for thread in (first, second):
                    if thread is not None:
                        thread.join(5)

        self.assertEqual(posted, ["first"])
        self.assertIn(results["first"][1].kind, ("state_changed", "not_connected"))
        self.assertIn(results["second"][1].kind, ("state_changed", "not_connected"))
        self.assertFalse(self.portal.queue_path().exists())
        self.assertFalse(self.portal.state_path().exists())

    def test_send_cli_outputs_text_and_clears_queue(self):
        server = self.start()
        self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_messages(
            server,
            idle=idle_item("msg_idle", HOST_CLOCK + 20),
            assistant=[
                assistant_item("msg_answer", HOST_CLOCK + 10, text="pong")
            ],
        )
        seen = self.add_prompt(server)

        code, out, err = self.run_cli(["send", "--json"], "olá")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"ok": True, "text": "pong"})
        self.assertIn("processando…", err)
        self.assertEqual(seen["body"]["text"], "olá")
        self.assertFalse(self.portal.queue_path().exists())
