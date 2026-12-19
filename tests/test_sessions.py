import json
import unittest
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN


def session(
    session_id,
    title="Sessão",
    directory="/home/u/proj",
    created=1765000000000,
    updated=1765000900000,
    project_id="proj-1",
):
    return {
        "id": session_id,
        "title": title,
        "location": {"directory": directory},
        "time": {"created": created, "updated": updated},
        "projectID": project_id,
    }


class SessionsTest(PortalCliTestCase):
    def add_sessions(self, server, sessions):
        server.add_route(
            "GET",
            "/api/session",
            lambda handler, body: (200, {"data": sessions, "cursor": {}}),
        )

    def last_query(self, server):
        return parse_qs(urlsplit(server.raw_paths[-1]).query)

    def test_bool_timestamps_are_not_treated_as_numbers(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(
            server,
            [session("ses_aaa", created=True, updated=False)],
        )

        code, out, _ = self.run_cli(["sessions", "desktop", "--json"])

        self.assertEqual(code, 0)
        item = json.loads(out)["sessions"][0]
        self.assertEqual(item["created"], 0)
        self.assertIsNone(item["updated"])

    def test_json_lists_root_sessions_in_host_order(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(
            server,
            [session("ses_aaa", "Parser"), session("ses_bbb", title=None)],
        )

        code, out, err = self.run_cli(["sessions", "desktop", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(
            [item["id"] for item in payload["sessions"]],
            ["ses_aaa", "ses_bbb"],
        )
        self.assertEqual(
            payload["sessions"][0],
            {
                "id": "ses_aaa",
                "title": "Parser",
                "directory": "/home/u/proj",
                "created": 1765000000000,
                "updated": 1765000900000,
                "projectID": "proj-1",
            },
        )
        self.assertIsNone(payload["sessions"][1]["title"])
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_query_uses_root_filters_and_default_limit(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(server, [])

        code, _, _ = self.run_cli(["sessions", "desktop", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_query(server),
            {
                "parentID": ["null"],
                "archived": ["false"],
                "order": ["desc"],
                "limit": ["20"],
            },
        )

    def test_limit_is_forwarded(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(server, [])

        code, _, _ = self.run_cli(["sessions", "desktop", "--limit", "5", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(self.last_query(server)["limit"], ["5"])

    def test_limit_is_clamped_between_1_and_100(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(server, [])

        self.run_cli(["sessions", "desktop", "--limit", "0", "--json"])
        self.assertEqual(self.last_query(server)["limit"], ["1"])

        self.run_cli(["sessions", "desktop", "--limit", "250", "--json"])
        self.assertEqual(self.last_query(server)["limit"], ["100"])

    def test_invalid_limit_is_usage_error(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)

        code, out, _ = self.run_cli(["sessions", "desktop", "--limit", "abc", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_new_host_session_appears_on_next_call(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        calls = {"count": 0}

        def dynamic(handler, body):
            calls["count"] += 1
            data = [session("ses_old")]
            if calls["count"] > 1:
                data.append(session("ses_new", "Criada depois"))
            return 200, {"data": data, "cursor": {}}

        server.add_route("GET", "/api/session", dynamic)

        _, first, _ = self.run_cli(["sessions", "desktop", "--json"])
        _, second, _ = self.run_cli(["sessions", "desktop", "--json"])

        self.assertEqual([item["id"] for item in json.loads(first)["sessions"]], ["ses_old"])
        self.assertEqual(
            [item["id"] for item in json.loads(second)["sessions"]],
            ["ses_old", "ses_new"],
        )

    def test_missing_updated_shows_dash_in_text(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(
            server,
            [
                {
                    "id": "ses_sem_tempo",
                    "title": "Sem tempo",
                    "location": {"directory": "/home/u/proj"},
                    "projectID": "proj-1",
                }
            ],
        )

        code, out, _ = self.run_cli(["sessions", "desktop"])

        self.assertEqual(code, 0)
        self.assertNotIn("1970", out)
        self.assertIn("  -", out)

    def test_text_shows_id_title_directory_and_updated(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(server, [session("ses_aaa", "Parser")])

        code, out, _ = self.run_cli(["sessions", "desktop"])

        self.assertEqual(code, 0)
        for expected in ("ses_aaa", "Parser", "/home/u/proj", "2025-12-06T06:01:40Z"):
            self.assertIn(expected, out)

    def test_empty_list_text_is_clear(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_sessions(server, [])

        code, out, _ = self.run_cli(["sessions", "desktop"])

        self.assertEqual(code, 0)
        self.assertIn("nenhuma", out)

    def test_unknown_alias_exits_2_without_http(self):
        code, out, _ = self.run_cli(["sessions", "nope", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "unknown_alias")

    def test_unauthorized_token_exits_3(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token="token-errado")

        code, out, _ = self.run_cli(["sessions", "desktop", "--json"])

        self.assertEqual(code, 3)
        error = json.loads(out)["error"]
        self.assertEqual(error["kind"], "unauthorized")
        self.assertEqual(error["status"], 401)


if __name__ == "__main__":
    unittest.main()
