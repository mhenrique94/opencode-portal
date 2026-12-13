import unittest
from contextlib import redirect_stderr
from io import StringIO

from cli_base import PortalCliTestCase, active_state, server_base
from mock_server import FIXTURE_TOKEN


def assistant(
    message_id,
    created,
    content,
    finish="stop",
    error=None,
):
    data = {
        "id": message_id,
        "type": "assistant",
        "time": {"created": created},
        "content": content,
    }
    if finish is not None:
        data["finish"] = finish
    if error is not None:
        data["error"] = error
    return data


def text(value):
    return {"type": "text", "text": value}


def reasoning(value):
    return {"type": "reasoning", "text": value}


class ExtractionTest(PortalCliTestCase):
    def connect(self, server):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )
        self.portal.state_write(active_state(server))

    def add_messages(self, server, items):
        server.add_route(
            "GET",
            "/api/session/ses_abc/message",
            lambda handler, body: (200, {"data": items, "cursor": {}}),
        )

    def run_extract(self, baseline_id=None, prompt_created_at=100, **kwargs):
        stderr = StringIO()
        error = None
        result = None
        with redirect_stderr(stderr):
            try:
                result = self.portal.last_assistant_text(
                    "ses_abc", baseline_id, prompt_created_at, **kwargs
                )
            except self.portal.PortalError as caught:
                error = caught
        return result, error, stderr.getvalue()

    def test_returns_last_stop_text(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant("msg_final", 300, [text("pong")], finish="stop"),
                assistant(
                    "msg_narration",
                    250,
                    [text("narração")],
                    finish="tool-calls",
                ),
            ],
        )

        (result, warning), error, stderr = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "pong")
        self.assertIsNone(warning)
        self.assertEqual(stderr, "")

    def test_ignores_assistant_after_idle(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant("msg_after", 500, [text("depois")], finish="stop"),
                assistant("msg_final", 300, [text("antes")], finish="stop"),
            ],
        )

        (result, warning), error, stderr = self.run_extract(
            prompt_created_at=100, idle_created_at=400
        )

        self.assertIsNone(error)
        self.assertEqual(result, "antes")
        self.assertIsNone(warning)
        self.assertEqual(stderr, "")

    def test_ignores_baseline_message(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant("msg_new", 300, [text("novo")], finish="stop"),
                assistant("msg_base", 100, [text("antigo")], finish="stop"),
            ],
        )

        (result, _), error, _ = self.run_extract(
            baseline_id="msg_base", prompt_created_at=100
        )

        self.assertIsNone(error)
        self.assertEqual(result, "novo")

    def test_only_baseline_is_no_response(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [assistant("msg_base", 100, [text("antigo")], finish="stop")],
        )

        result, error, _ = self.run_extract(
            baseline_id="msg_base", prompt_created_at=100
        )

        self.assertIsNone(result)
        self.assertEqual(error.kind, "no_response")

    def test_ignores_old_messages(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [assistant("msg_old", 100, [text("antigo")], finish="stop")],
        )

        result, error, _ = self.run_extract(prompt_created_at=200)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "no_response")

    def test_concatenates_text_blocks_in_order(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant(
                    "msg_final",
                    300,
                    [text("a"), reasoning("ignorar"), text("b")],
                    finish="stop",
                )
            ],
        )

        (result, _), error, _ = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "a\n\nb")

    def test_strips_ansi(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant(
                    "msg_final",
                    300,
                    [text("\x1b[31mvermelho\x1b[0m")],
                    finish="stop",
                )
            ],
        )

        (result, _), error, _ = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "vermelho")

    def test_length_returns_text_with_warning(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [assistant("msg_final", 300, [text("parcial")], finish="length")],
        )

        (result, warning), error, stderr = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "parcial")
        self.assertIn("truncada", warning)
        self.assertIn("truncada", stderr)

    def test_content_filter_returns_text_with_warning(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant(
                    "msg_final",
                    300,
                    [text("filtrado")],
                    finish="content-filter",
                )
            ],
        )

        (result, warning), error, stderr = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "filtrado")
        self.assertIn("filtro", warning)
        self.assertIn("filtro", stderr)

    def test_missing_finish_returns_text_with_warning(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [assistant("msg_final", 300, [text("sem finish")], finish=None)],
        )

        (result, warning), error, stderr = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "sem finish")
        self.assertIn("finish", warning)
        self.assertIn("finish", stderr)

    def test_finish_error_is_remote_error(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant(
                    "msg_final",
                    300,
                    [text("quebrou")],
                    finish="error",
                    error={"message": "falhou"},
                )
            ],
        )

        result, error, _ = self.run_extract()

        self.assertIsNone(result)
        self.assertEqual(error.kind, "remote_error")
        self.assertIn("falhou", error.message)

    def test_error_in_any_new_message_is_remote_error(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant(
                    "msg_tool",
                    300,
                    [text("narração")],
                    finish="tool-calls",
                    error={"message": "boom"},
                ),
                assistant("msg_final", 250, [text("final")], finish="stop"),
            ],
        )

        result, error, _ = self.run_extract()

        self.assertIsNone(result)
        self.assertEqual(error.kind, "remote_error")
        self.assertIn("boom", error.message)

    def test_tool_calls_and_unknown_are_ignored(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant("msg_unknown", 300, [text("x")], finish="unknown"),
                assistant("msg_tool", 250, [text("y")], finish="tool-calls"),
            ],
        )

        result, error, _ = self.run_extract()

        self.assertIsNone(result)
        self.assertEqual(error.kind, "no_response")

    def test_no_text_is_no_response(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [assistant("msg_final", 300, [reasoning("só raciocínio")], finish="stop")],
        )

        result, error, _ = self.run_extract()

        self.assertIsNone(result)
        self.assertEqual(error.kind, "no_response")

    def test_older_stop_is_used_when_newer_has_no_text(self):
        server = self.start()
        self.connect(server)
        self.add_messages(
            server,
            [
                assistant("msg_new", 300, [reasoning("sem texto")], finish="stop"),
                assistant("msg_old", 250, [text("final")], finish="stop"),
            ],
        )

        (result, _), error, _ = self.run_extract()

        self.assertIsNone(error)
        self.assertEqual(result, "final")

    def test_missing_session_is_not_found(self):
        server = self.start()
        self.connect(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/message",
            lambda handler, body: (404, {"message": "not found"}),
        )

        result, error, _ = self.run_extract()

        self.assertIsNone(result)
        self.assertEqual(error.kind, "session_not_found")

    def test_unauthorized_is_reported(self):
        server = self.start()
        self.connect(server)
        server.add_route(
            "GET",
            "/api/session/ses_abc/message",
            lambda handler, body: (401, {"message": "unauthorized"}),
        )

        result, error, _ = self.run_extract()

        self.assertIsNone(result)
        self.assertEqual(error.kind, "unauthorized")


if __name__ == "__main__":
    unittest.main()
