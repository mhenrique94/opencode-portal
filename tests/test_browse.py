import json
import unittest
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN


class BrowseTest(PortalCliTestCase):
    def add_listing(self, server, location, entries):
        server.add_route(
            "GET",
            "/api/fs/list",
            lambda handler, body: (
                200,
                {"location": {"directory": location}, "data": entries},
            ),
        )

    def last_query(self, server):
        return parse_qs(urlsplit(server.raw_paths[-1]).query)

    def test_json_lists_only_directories_relative_to_location(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "/home/u/proj",
            [
                {"path": "src/", "type": "directory"},
                {"path": "README.md", "type": "file"},
                {"path": "../shared/", "type": "directory"},
            ],
        )

        code, out, err = self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["path"], "/home/u/proj")
        self.assertEqual(payload["parent"], "/home/u")
        self.assertEqual(
            payload["entries"],
            [
                {
                    "name": "src",
                    "path": "/home/u/proj/src",
                    "type": "directory",
                },
                {
                    "name": "shared",
                    "path": "/home/u/shared",
                    "type": "directory",
                },
            ],
        )
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_omitted_path_is_not_sent(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(server, "/home/u/proj", [])

        self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(server.raw_paths[-1], "/api/fs/list")

    def test_relative_path_is_resolved_against_location(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "/home/u/proj",
            [
                {"path": "proj/lib/", "type": "directory"},
                {"path": "proj/main.py", "type": "file"},
            ],
        )

        code, out, _ = self.run_cli(["browse", "desktop", "src", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(server.raw_paths[-2], "/api/fs/list")
        self.assertEqual(
            self.last_query(server), {"path": ["/home/u/proj/src"]}
        )
        payload = json.loads(out)
        self.assertEqual(payload["path"], "/home/u/proj/src")
        self.assertEqual(payload["parent"], "/home/u/proj")
        self.assertEqual(
            [entry["path"] for entry in payload["entries"]],
            ["/home/u/proj/proj/lib"],
        )

    def test_dotdot_uses_parent_path(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "/home/u/proj",
            [{"path": "../other/", "type": "directory"}],
        )

        code, out, _ = self.run_cli(["browse", "desktop", "..", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(self.last_query(server), {"path": ["/home/u"]})
        payload = json.loads(out)
        self.assertEqual(payload["path"], "/home/u")
        self.assertEqual(payload["parent"], "/home")
        self.assertEqual(payload["entries"][0]["path"], "/home/u/other")

    def test_absolute_input_is_used_as_is(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "/home/u/proj",
            [{"path": "../../../srv/app/sub/", "type": "directory"}],
        )

        code, out, _ = self.run_cli(["browse", "desktop", "/srv/app", "--json"])

        self.assertEqual(code, 0)
        self.assertEqual(len(server.raw_paths), 1)
        self.assertEqual(self.last_query(server), {"path": ["/srv/app"]})
        payload = json.loads(out)
        self.assertEqual(payload["path"], "/srv/app")
        self.assertEqual(payload["parent"], "/srv")
        self.assertEqual(payload["entries"][0]["path"], "/srv/app/sub")

    def test_windows_entries_are_resolved_or_kept_absolute(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "C:\\Users\\user",
            [
                {"path": "Documents/", "type": "directory"},
                {"path": "E:\\GameZ\\GTA VI/", "type": "directory"},
            ],
        )

        code, out, _ = self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["path"], "C:\\Users\\user")
        self.assertEqual(payload["parent"], "C:\\Users")
        self.assertEqual(
            payload["entries"],
            [
                {
                    "name": "Documents",
                    "path": "C:\\Users\\user\\Documents",
                    "type": "directory",
                },
                {
                    "name": "GTA VI",
                    "path": "E:\\GameZ\\GTA VI",
                    "type": "directory",
                },
            ],
        )

    def test_unc_entry_is_accepted_as_is(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "C:\\Users\\user",
            [{"path": "\\\\server\\share\\pasta\\", "type": "directory"}],
        )

        code, out, _ = self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["entries"][0]["path"], "\\\\server\\share\\pasta")

    def test_root_has_no_parent(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(server, "/", [{"path": "home/", "type": "directory"}])

        code, out, _ = self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["path"], "/")
        self.assertIsNone(payload["parent"])

    def test_text_shows_current_path_parent_and_numbered_items(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(
            server,
            "/home/u/proj",
            [
                {"path": "src/", "type": "directory"},
                {"path": "lib/", "type": "directory"},
            ],
        )

        code, out, _ = self.run_cli(["browse", "desktop"])

        self.assertEqual(code, 0)
        for expected in ("/home/u/proj", "/home/u", "1.", "src", "2.", "lib"):
            self.assertIn(expected, out)

    def test_empty_listing_text_is_clear(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(server, "/home/u/proj", [])

        code, out, _ = self.run_cli(["browse", "desktop"])

        self.assertEqual(code, 0)
        self.assertIn("nenhum", out)

    def test_never_calls_location(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_listing(server, "/home/u/proj", [])

        self.run_cli(["browse", "desktop", "--json"])

        self.assertNotIn(("GET", "/api/location"), server.requests)

    def test_tilde_path_is_rejected(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)

        code, out, _ = self.run_cli(["browse", "desktop", "~/x", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "invalid_usage")
        self.assertEqual(server.requests, [])

    def test_unknown_alias_exits_2_without_http(self):
        code, out, _ = self.run_cli(["browse", "nope", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "unknown_alias")


if __name__ == "__main__":
    unittest.main()
