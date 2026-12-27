import json
import re
import unittest
import urllib.error
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN


def session_data(session_id, title=None, directory="/srv/novo"):
    return {
        "id": session_id,
        "title": title,
        "location": {"directory": directory},
        "time": {"created": 1765000000000, "updated": 1765000900000},
        "projectID": "proj-1",
    }


class NewDirTest(PortalCliTestCase):
    def setUp(self):
        super().setUp()
        self.created = []

    def connect(self, server):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )

    def add_fs_list(self, server, status=200):
        def listing(handler, body):
            if status != 200:
                return status, {"message": "not found"}
            return 200, {"location": {"directory": "/srv/novo"}, "data": []}

        server.add_route("GET", "/api/fs/list", listing)

    def add_create(self, server):
        def create(handler, body):
            payload = json.loads(body)
            self.created.append(payload)
            info = session_data(
                payload["id"],
                title=payload.get("title"),
                directory=payload["location"]["directory"],
            )
            return 200, {"data": info}

        server.add_route("POST", "/api/session", create)

    def read_state(self):
        return json.loads(
            (self.data_dir / "active-chat-1.json").read_text(encoding="utf-8")
        )

    def test_creates_session_in_absolute_directory(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)
        self.add_create(server)

        code, out, _ = self.run_cli(
            [
                "use",
                "desktop",
                "--new-dir",
                "/srv/novo/",
                "--title",
                "Nova sessão",
                "--json",
            ]
        )

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertRegex(payload["sessionID"], r"^ses_[0-9a-f]+$")
        self.assertEqual(payload["title"], "Nova sessão")
        self.assertEqual(payload["directory"], "/srv/novo")
        self.assertEqual(len(self.created), 1)
        self.assertEqual(
            self.created[0],
            {
                "id": payload["sessionID"],
                "title": "Nova sessão",
                "location": {"directory": "/srv/novo"},
            },
        )
        self.assertEqual(
            parse_qs(
                urlsplit(
                    [
                        raw
                        for raw in server.raw_paths
                        if raw.startswith("/api/fs/list")
                    ][-1]
                ).query
            ),
            {"path": ["/srv/novo"]},
        )
        state = self.read_state()
        self.assertEqual(state["sessionID"], payload["sessionID"])
        self.assertEqual(state["title"], "Nova sessão")
        self.assertEqual(state["directory"], "/srv/novo")
        self.assertTrue(state["auto"])
        self.assertFalse(self.portal.queue_path().exists())
        self.assertTrue(
            all(
                not raw.startswith("/api/location")
                for raw in server.raw_paths
            )
        )

    def test_relative_path_fails_without_session(self):
        server = self.start()
        self.connect(server)

        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "relativo", "--json"]
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])
        self.assertFalse((self.data_dir / "active-chat-1.json").exists())
        self.assertFalse(self.portal.queue_path().exists())

    def test_tilde_path_fails_without_session(self):
        server = self.start()
        self.connect(server)

        code, out, _ = self.run_cli(["use", "desktop", "--new-dir", "~/x", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_missing_folder_fails_without_session(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server, status=404)

        code, _, _ = self.run_cli(["use", "desktop", "--new-dir", "/srv/novo"])

        self.assertNotEqual(code, 0)
        self.assertNotIn(("POST", "/api/session"), server.requests)
        self.assertFalse((self.data_dir / "active-chat-1.json").exists())
        self.assertFalse(self.portal.queue_path().exists())

    def test_malformed_fs_list_fails_before_creating_session(self):
        server = self.start()
        self.connect(server)
        self.add_create(server)
        server.add_route(
            "GET", "/api/fs/list", lambda handler, body: (200, {"unexpected": True})
        )

        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "/srv/novo", "--json"]
        )

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")
        self.assertNotIn(("POST", "/api/session"), server.requests)
        self.assertFalse(self.portal.queue_path().exists())

    def test_fs_list_with_invalid_data_fails_before_creating_session(self):
        server = self.start()
        self.connect(server)
        self.add_create(server)
        server.add_route(
            "GET",
            "/api/fs/list",
            lambda handler, body: (
                200,
                {"location": {"directory": "/srv/novo"}, "data": "nope"},
            ),
        )

        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "/srv/novo", "--json"]
        )

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")
        self.assertNotIn(("POST", "/api/session"), server.requests)
        self.assertFalse(self.portal.queue_path().exists())

    def test_timeout_preserves_previous_session_retry_item(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)
        self.portal.queue_append(
            {
                "kind": "session",
                "id": "ses_old",
                "pathHash": self.portal._sha256_text("/srv/antigo"),
                "titleHash": self.portal._sha256_text(""),
                "status": "in_flight",
                "startedAt": self.portal._now_iso(),
            }
        )

        with mock.patch.object(
            self.portal, "http_post_json", side_effect=TimeoutError("timeout")
        ):
            code, _, _ = self.run_cli(["use", "desktop", "--new-dir", "/srv/novo"])

        self.assertEqual(code, 5)
        ids = [item["id"] for item in self.portal.queue_load()]
        self.assertIn("ses_old", ids)
        self.assertEqual(len(ids), 2)

    def test_timeout_keeps_session_item_and_retry_reuses_id(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)

        with mock.patch.object(
            self.portal, "http_post_json", side_effect=TimeoutError("timeout")
        ):
            code, out, _ = self.run_cli(
                ["use", "desktop", "--new-dir", "/srv/novo", "--json"]
            )

        self.assertEqual(code, 5)
        self.assertEqual(json.loads(out)["error"]["kind"], "timeout")
        items = self.portal.queue_load()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "session")
        created_id = items[0]["id"]
        self.assertRegex(created_id, r"^ses_[0-9a-f]+$")
        self.assertEqual(
            set(items[0]),
            {"kind", "id", "pathHash", "titleHash", "status", "startedAt"},
        )
        self.assertEqual(items[0]["status"], "in_flight")
        self.assertTrue(items[0]["pathHash"].startswith("sha256:"))
        self.assertTrue(items[0]["titleHash"].startswith("sha256:"))
        self.assertFalse((self.data_dir / "active-chat-1.json").exists())

        self.add_create(server)
        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "/srv/novo", "--retry", "--json"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["sessionID"], created_id)
        self.assertEqual([item["id"] for item in self.created], [created_id])
        self.assertFalse(self.portal.queue_path().exists())

    def test_non_timeout_errors_remove_session_item(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)
        cases = (
            ("offline", {"side_effect": urllib.error.URLError("sem rede")}, 3, "offline"),
            ("unauthorized", {"return_value": (401, b"")}, 3, "unauthorized"),
            ("http_500", {"return_value": (500, b"")}, 4, "remote_error"),
        )
        for name, patch_kwargs, expected_code, expected_kind in cases:
            with self.subTest(name=name):
                with mock.patch.object(self.portal, "http_post_json", **patch_kwargs):
                    code, out, _ = self.run_cli(
                        ["use", "desktop", "--new-dir", "/srv/novo", "--json"]
                    )
                self.assertEqual(code, expected_code)
                self.assertEqual(json.loads(out)["error"]["kind"], expected_kind)
                self.assertFalse(self.portal.queue_path().exists())

    def test_retry_without_item_is_invalid_usage(self):
        server = self.start()
        self.connect(server)

        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "/srv/novo", "--retry", "--json"]
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_retry_with_divergent_title_is_invalid_usage(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)

        with mock.patch.object(
            self.portal, "http_post_json", side_effect=TimeoutError("timeout")
        ):
            code, _, _ = self.run_cli(
                ["use", "desktop", "--new-dir", "/srv/novo", "--title", "A"]
            )

        self.assertEqual(code, 5)
        self.add_create(server)
        code, out, _ = self.run_cli(
            [
                "use",
                "desktop",
                "--new-dir",
                "/srv/novo",
                "--title",
                "B",
                "--retry",
                "--json",
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(self.created, [])
        self.assertTrue(self.portal.queue_path().exists())

    def test_retry_with_missing_folder_keeps_item(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)

        with mock.patch.object(
            self.portal, "http_post_json", side_effect=TimeoutError("timeout")
        ):
            code, _, _ = self.run_cli(["use", "desktop", "--new-dir", "/srv/novo"])

        self.assertEqual(code, 5)
        self.add_fs_list(server, status=404)
        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "/srv/novo", "--retry", "--json"]
        )

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")
        self.assertNotIn(("POST", "/api/session"), server.requests)
        self.assertTrue(self.portal.queue_path().exists())

    def test_without_retry_generates_a_new_id(self):
        server = self.start()
        self.connect(server)
        self.add_fs_list(server)

        with mock.patch.object(
            self.portal, "http_post_json", side_effect=TimeoutError("timeout")
        ):
            code, _, _ = self.run_cli(["use", "desktop", "--new-dir", "/srv/novo"])

        self.assertEqual(code, 5)
        failed_id = self.portal.queue_load()[0]["id"]

        self.add_create(server)
        code, out, _ = self.run_cli(
            ["use", "desktop", "--new-dir", "/srv/novo", "--json"]
        )

        self.assertEqual(code, 0)
        new_id = json.loads(out)["sessionID"]
        self.assertNotEqual(new_id, failed_id)
        self.assertEqual([item["id"] for item in self.created], [new_id])
        self.assertFalse(re.search(re.escape(failed_id), out))
