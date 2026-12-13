"""Testes de detecção e envelope dos formulários pendentes."""

import unittest

from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    form_item,
)


class FormsTest(TransportTestCase):
    def test_session_form_envelope_preserves_fields(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        form = form_item()
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
            lambda handler, body: (200, {"data": [form]}),
        )

        result, error, _ = self._run(
            self.portal.handle_forms,
            state,
            ["ses_abc"],
            "/home/u/proj",
            source="precheck",
        )

        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["source"], "precheck")
        self.assertEqual(
            error.details["form"],
            {
                "id": "frm_1",
                "sessionID": "ses_abc",
                "title": "Qual abordagem?",
                "fields": form["fields"],
            },
        )

    def test_child_form_is_detected(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/session/ses_child/form",
            lambda handler, body: (
                200,
                {"data": [form_item("frm_child", "ses_child")]},
            ),
        )

        result, error, _ = self._run(
            self.portal.handle_forms,
            state,
            ["ses_abc", "ses_child"],
            "/home/u/proj",
            source="turn",
        )

        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["form"]["id"], "frm_child")
        self.assertEqual(error.details["form"]["sessionID"], "ses_child")

    def test_global_form_is_detected(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [form_item("frm_global", "ses_global")],
                },
            ),
        )

        result, error, _ = self._run(
            self.portal.handle_forms,
            state,
            ["ses_abc"],
            "/home/u/proj",
            source="turn",
        )

        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["form"]["id"], "frm_global")

    def test_without_forms_continues(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)

        result, error, _ = self._run(
            self.portal.handle_forms,
            state,
            ["ses_abc"],
            "/home/u/proj",
            source="turn",
        )

        self.assertIsNone(error)
        self.assertIsNone(result)

    def test_wait_reports_form_with_turn_source(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_wait(server, lambda handler, body: (204, None))
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
            lambda handler, body: (200, {"data": [form_item()]}),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["source"], "turn")
        self.assertEqual(error.details["form"]["id"], "frm_1")

    def test_running_subagent_does_not_hide_pending_form(self):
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
            "/api/session/ses_abc/form",
            lambda handler, body: (200, {"data": [form_item()]}),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["source"], "turn")
        self.assertEqual(error.details["form"]["id"], "frm_1")

    def test_send_prompt_preserves_queue_on_turn_question(self):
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

        def forms(request, body):
            calls["count"] += 1
            if calls["count"] == 1:
                return 200, {"data": []}
            return 200, {"data": [form_item()]}

        server.add_route("GET", "/api/session/ses_abc/form", forms)

        result, error, _ = self.run_send(state, "pergunta no turno")

        self.assertIsNone(result)
        self.assertEqual(error.kind, "question")
        self.assertEqual(error.details["source"], "turn")
        items = self.portal.queue_load()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "in_flight")


if __name__ == "__main__":
    unittest.main()
