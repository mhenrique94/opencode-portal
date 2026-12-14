"""Testes de tolerância a relógio do host diferente do relógio local."""

import threading
import unittest

from transport_base import (
    TransportTestCase,
    assistant_item,
    idle_item,
)

# 2000-01-01, muito distante do relógio local dos testes.
SKEW_CLOCK = 946684800000


class ClockSkewTest(TransportTestCase):
    def test_send_with_host_clock_far_in_the_past_returns_text(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_messages(
            server,
            baseline=assistant_item(
                "msg_base", SKEW_CLOCK - 100, text="resposta antiga"
            ),
            idle=idle_item("msg_idle", SKEW_CLOCK + 10),
            assistant=assistant_item(
                "msg_answer", SKEW_CLOCK + 10, text="pong do host"
            ),
        )
        self.add_wait(server, lambda handler, body: (204, None))
        self.add_prompt(server, created=SKEW_CLOCK)

        result, error, stderr = self.run_send(state, "oi")

        self.assertIsNone(error)
        self.assertEqual(result["text"], "pong do host")
        self.assertFalse(self.portal.queue_path().exists())
        self.assert_token_not_leaked("", stderr)

    def test_running_jobs_filter_uses_only_host_times(self):
        server = self.start()
        state = self.connect(server)
        server.add_route(
            "GET",
            "/api/experimental/job",
            lambda handler, body: (
                200,
                {
                    "data": [
                        {
                            "id": "job_new",
                            "sessionID": "ses_abc",
                            "status": "running",
                            "time": {"started": SKEW_CLOCK + 10},
                        },
                        {
                            "id": "job_old",
                            "sessionID": "ses_abc",
                            "status": "running",
                            "time": {"started": SKEW_CLOCK - 10},
                        },
                    ]
                },
            ),
        )

        jobs = self.portal.running_jobs(state, "ses_abc", SKEW_CLOCK)

        self.assertEqual([job["id"] for job in jobs], ["job_new"])

    def test_wait_with_running_job_uses_host_prompt_time(self):
        server = self.start()
        state = self.connect(server)
        self.add_precheck_routes(server)
        self.add_empty_probes(server)
        self.add_messages(
            server, idle=idle_item("msg_idle", SKEW_CLOCK + 10)
        )
        self.add_wait(server, lambda handler, body: (204, None))
        calls = {"count": 0}

        def jobs(handler, body):
            calls["count"] += 1
            if calls["count"] == 1:
                return 200, {
                    "data": [
                        {
                            "id": "job_1",
                            "sessionID": "ses_abc",
                            "status": "running",
                            "time": {"started": SKEW_CLOCK + 10},
                        }
                    ]
                }
            return 200, {"data": []}

        server.add_route("GET", "/api/experimental/job", jobs)
        results = {}

        def worker():
            results["value"] = self.run_wait(
                state, prompt_created_at=SKEW_CLOCK
            )

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        thread.join(5)

        self.assertFalse(thread.is_alive(), "wait ficou preso no relógio do host")
        result, error, stderr = results["value"]
        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls["count"], 2)
        self.assert_token_not_leaked("", stderr)


if __name__ == "__main__":
    unittest.main()
