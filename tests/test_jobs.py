import unittest

from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    child_session_item,
    idle_item,
)


def job(kind, status, started, job_id="job_1", child=None, title=None):
    data = {
        "kind": kind,
        "id": job_id,
        "sessionID": "ses_abc",
        "status": status,
        "time": {"started": started},
    }
    if child is not None:
        data["childSessionID"] = child
    if title is not None:
        data["title"] = title
    return data


class JobsTest(TransportTestCase):
    def prepare(self, server, *, probes=True):
        state = self.connect(server)
        self.add_wait(server, lambda handler, body: (204, None))
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 100))
        if probes:
            self.add_empty_probes(server)
        return state

    def test_running_subagent_blocks_until_completed(self):
        server = self.start()
        state = self.prepare(server)
        server.add_route(
            "GET",
            "/api/session/active",
            lambda handler, body: (200, {"data": {}}),
        )
        calls = {"count": 0}

        def jobs(handler, body):
            calls["count"] += 1
            status = "running" if calls["count"] < 3 else "completed"
            return 200, {
                "data": [
                    job(
                        "subagent",
                        status,
                        HOST_CLOCK + 10,
                        job_id="job_sub",
                        child="ses_child",
                    )
                ]
            }

        server.add_route("GET", "/api/experimental/job", jobs)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls["count"], 3)

    def test_running_job_before_prompt_is_ignored(self):
        server = self.start()
        state = self.prepare(server)
        server.add_route(
            "GET",
            "/api/experimental/job",
            lambda handler, body: (
                200,
                {"data": [job("shell", "running", HOST_CLOCK - 1)]},
            ),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(result["background"], [])

    def test_pending_inbox_blocks_until_cleared(self):
        server = self.start()
        state = self.prepare(server)
        calls = {"count": 0}

        def inbox(handler, body):
            calls["count"] += 1
            items = (
                [
                    {
                        "id": "msg_wake",
                        "time": {"created": HOST_CLOCK + 10},
                        "type": "synthetic",
                        "delivery": "steer",
                    }
                ]
                if calls["count"] < 3
                else []
            )
            return 200, {"data": items}

        server.add_route("GET", "/api/session/ses_abc/inbox", inbox)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls["count"], 3)

    def test_inbox_item_before_prompt_does_not_block(self):
        server = self.start()
        state = self.prepare(server)
        calls = {"count": 0}

        def inbox(handler, body):
            calls["count"] += 1
            return 200, {
                "data": [
                    {
                        "id": "msg_old",
                        "time": {"created": HOST_CLOCK - 1},
                        "type": "synthetic",
                        "delivery": "steer",
                    }
                ]
            }

        server.add_route("GET", "/api/session/ses_abc/inbox", inbox)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls["count"], 1)

    def test_active_target_blocks_until_cleared(self):
        server = self.start()
        state = self.prepare(server)
        calls = {"count": 0}

        def active(handler, body):
            calls["count"] += 1
            data = {"ses_abc": {"type": "running"}} if calls["count"] < 2 else {}
            return 200, {"data": data}

        server.add_route("GET", "/api/session/active", active)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls["count"], 2)

    def test_unrelated_active_session_does_not_block(self):
        server = self.start()
        state = self.prepare(server)
        calls = {"count": 0}

        def active(handler, body):
            calls["count"] += 1
            return 200, {"data": {"ses_outra": {"type": "running"}}}

        server.add_route("GET", "/api/session/active", active)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(calls["count"], 1)

    def test_preexisting_child_does_not_block_idle(self):
        server = self.start()
        state = self.connect(server)
        self.add_empty_probes(server)
        self.add_wait(server, lambda handler, body: (204, None))
        self.add_messages(server, idle=idle_item("msg_idle", HOST_CLOCK + 100))
        server.add_route(
            "GET",
            "/api/session",
            lambda handler, body: (
                200,
                {"data": [child_session_item()], "cursor": {}},
            ),
        )
        for field in ("permission", "form"):
            server.add_route(
                "GET",
                f"/api/session/ses_child/{field}",
                lambda handler, body: (200, {"data": []}),
            )
        server.add_route(
            "GET",
            "/api/session/active",
            lambda handler, body: (
                200,
                {"data": {"ses_child": {"type": "running"}}},
            ),
        )

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")

    def test_active_sessions_only_returns_target_and_children(self):
        server = self.start()
        state = self.connect(server)
        server.add_route(
            "GET",
            "/api/session/active",
            lambda handler, body: (
                200,
                {
                    "data": {
                        "ses_abc": {"type": "running"},
                        "ses_child": {"type": "running"},
                        "ses_outra": {"type": "running"},
                    }
                },
            ),
        )

        active = self.portal.active_sessions(
            state, "ses_abc", ["ses_child"]
        )

        self.assertEqual(set(active), {"ses_abc", "ses_child"})

    def test_child_active_after_job_completes_still_blocks(self):
        server = self.start()
        state = self.prepare(server)
        jobs_calls = {"count": 0}
        active_calls = {"count": 0}

        def jobs(handler, body):
            jobs_calls["count"] += 1
            status = "running" if jobs_calls["count"] == 1 else "completed"
            return 200, {
                "data": [
                    job(
                        "subagent",
                        status,
                        HOST_CLOCK + 10,
                        job_id="job_sub",
                        child="ses_child",
                    )
                ]
            }

        def active(handler, body):
            active_calls["count"] += 1
            data = (
                {"ses_child": {"type": "running"}}
                if active_calls["count"] < 3
                else {}
            )
            return 200, {"data": data}

        server.add_route("GET", "/api/experimental/job", jobs)
        server.add_route("GET", "/api/session/active", active)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertEqual(jobs_calls["count"], 4)
        self.assertEqual(active_calls["count"], 3)

    def test_failed_idle_waits_for_running_subagent(self):
        server = self.start()
        state = self.connect(server)
        self.add_wait(server, lambda handler, body: (204, None))
        self.add_messages(
            server,
            idle=idle_item(
                "msg_idle",
                HOST_CLOCK + 100,
                outcome="failed",
                error={"type": "provider", "message": "boom"},
            ),
        )
        self.add_empty_probes(server)
        calls = {"count": 0}

        def jobs(handler, body):
            calls["count"] += 1
            status = "running" if calls["count"] == 1 else "completed"
            return 200, {
                "data": [
                    job(
                        "subagent",
                        status,
                        HOST_CLOCK + 10,
                        job_id="job_sub",
                        child="ses_child",
                    )
                ]
            }

        server.add_route("GET", "/api/experimental/job", jobs)

        result, error, _ = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(result)
        self.assertEqual(error.kind, "remote_error")
        self.assertIn("boom", error.message)
        self.assertEqual(calls["count"], 2)

    def test_probe_503_degrades_like_missing_endpoint(self):
        server = self.start()
        state = self.prepare(server, probes=False)
        self.add_empty_forms(server)
        for path in (
            "/api/experimental/job",
            "/api/session/ses_abc/inbox",
            "/api/session/active",
        ):
            server.add_route(
                "GET", path, lambda handler, body: (503, {"message": "unavailable"})
            )

        result, error, stderr = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertIn("/api/experimental/job", stderr)
        self.assertIn("/api/session/active", stderr)

    def test_missing_probe_endpoints_warn_and_use_only_active_session(self):
        server = self.start()
        state = self.prepare(server, probes=False)
        self.add_empty_forms(server)

        result, error, stderr = self.run_wait(state, prompt_created_at=HOST_CLOCK)

        self.assertIsNone(error)
        self.assertEqual(result["idle"]["id"], "msg_idle")
        self.assertIn("/api/experimental/job", stderr)
        self.assertIn("inbox", stderr)
        self.assertIn("/api/session/active", stderr)

    def test_background_jobs_return_text_and_background(self):
        kinds = ("shell", "image", "video", "codemode")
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
        self.add_wait(server, lambda handler, body: (204, None))
        self.add_empty_probes(server)

        for kind in kinds:
            with self.subTest(kind=kind):
                server.add_route(
                    "GET",
                    "/api/experimental/job",
                    lambda handler, body, kind=kind: (
                        200,
                        {
                            "data": [
                                job(
                                    kind,
                                    "running",
                                    HOST_CLOCK + 10,
                                    job_id="sh_1",
                                    title="dev server",
                                )
                            ]
                        },
                    ),
                )

                result, error, _ = self.run_send(state, f"tarefa {kind}")

                self.assertIsNone(error)
                self.assertEqual(result["text"], "pong")
                self.assertEqual(
                    result["background"],
                    [{"kind": kind, "id": "sh_1", "title": "dev server"}],
                )


if __name__ == "__main__":
    unittest.main()
