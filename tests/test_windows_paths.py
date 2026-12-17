"""Testes de caminhos Windows/UNC no `browse` e no `use --new-dir`."""

import json
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name):
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


class WindowsPathsTest(PortalCliTestCase):
    def connect(self, server):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )

    def add_listing(self, server, payload):
        server.add_route(
            "GET",
            "/api/fs/list",
            lambda handler, body: (200, payload),
        )

    def add_create(self, server):
        created = []

        def create(handler, body):
            payload = json.loads(body.decode("utf-8"))
            created.append(payload)
            return 200, {"data": payload}

        server.add_route("POST", "/api/session", create)
        return created

    def fs_requests(self, server):
        return [
            raw
            for raw in server.raw_paths
            if urlsplit(raw).path == "/api/fs/list"
        ]

    def last_fs_query(self, server):
        return parse_qs(urlsplit(self.fs_requests(server)[-1]).query)

    def test_browse_windows_fixture_resolves_drive_paths_and_spaces(self):
        server = self.start()
        self.connect(server)
        self.add_listing(server, load_fixture("fs_list_windows.json"))

        code, out, err = self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(code, 0, out + err)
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
                    "name": "My Projects",
                    "path": "C:\\Users\\user\\My Projects",
                    "type": "directory",
                },
                {
                    "name": "Projetos Ativos",
                    "path": "C:/Users/user/Projetos Ativos",
                    "type": "directory",
                },
                {
                    "name": "GTA VI",
                    "path": "E:\\GameZ\\GTA VI",
                    "type": "directory",
                },
            ],
        )
        self.assertNotIn(("GET", "/api/location"), server.requests)
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_browse_unc_fixture_resolves_relative_and_absolute_entries(self):
        server = self.start()
        self.connect(server)
        self.add_listing(server, load_fixture("fs_list_unc.json"))

        code, out, err = self.run_cli(["browse", "desktop", "--json"])

        self.assertEqual(code, 0, out + err)
        payload = json.loads(out)
        self.assertEqual(payload["path"], "\\\\nas\\projects\\Ativos")
        self.assertEqual(payload["parent"], "\\\\nas\\projects")
        self.assertEqual(
            payload["entries"],
            [
                {
                    "name": "relatório 2026",
                    "path": "\\\\nas\\projects\\Ativos\\relatório 2026",
                    "type": "directory",
                },
                {
                    "name": "Pasta Compartilhada",
                    "path": "\\\\nas\\arquivos\\Pasta Compartilhada",
                    "type": "directory",
                },
                {
                    "name": "Outra Pasta",
                    "path": "//nas/arquivos/Outra Pasta",
                    "type": "directory",
                },
            ],
        )
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_browse_absolute_windows_and_unc_paths_with_spaces(self):
        cases = (
            (
                "fs_list_windows.json",
                "C:\\Users\\user\\My Projects\\",
                "C:\\Users\\user\\My Projects",
                "C:\\Users\\user\\Documents",
            ),
            (
                "fs_list_windows.json",
                "E:\\GameZ\\GTA VI\\",
                "E:\\GameZ\\GTA VI",
                "C:\\Users\\user\\Documents",
            ),
            (
                "fs_list_unc.json",
                "\\\\nas\\projects\\Ativos\\Sub Pasta\\",
                "\\\\nas\\projects\\Ativos\\Sub Pasta",
                "\\\\nas\\projects\\Ativos\\relatório 2026",
            ),
        )
        for fixture_name, raw_path, expected, entry_path in cases:
            with self.subTest(path=raw_path):
                server = self.start()
                self.connect(server)
                self.add_listing(server, load_fixture(fixture_name))

                code, out, err = self.run_cli(
                    ["browse", "desktop", raw_path, "--json"]
                )

                self.assertEqual(code, 0, out + err)
                payload = json.loads(out)
                self.assertEqual(payload["path"], expected)
                self.assertEqual(payload["entries"][0]["path"], entry_path)
                self.assertEqual(self.last_fs_query(server), {"path": [expected]})
                self.assertEqual(len(self.fs_requests(server)), 1)

    def test_browse_drive_root_has_no_parent(self):
        server = self.start()
        self.connect(server)
        self.add_listing(
            server,
            {
                "location": {"directory": "C:\\"},
                "data": [{"path": "Users/", "type": "directory"}],
            },
        )

        code, out, err = self.run_cli(["browse", "desktop", "C:\\", "--json"])

        self.assertEqual(code, 0, out + err)
        payload = json.loads(out)
        self.assertEqual(payload["path"], "C:\\")
        self.assertIsNone(payload["parent"])
        self.assertEqual(payload["entries"][0]["path"], "C:\\Users")
        self.assertEqual(self.last_fs_query(server), {"path": ["C:\\"]})

    def test_use_new_dir_accepts_windows_path_with_spaces_and_trailing_slash(self):
        cases = (
            (
                "C:\\Users\\user\\My Projects\\",
                "C:\\Users\\user\\My Projects",
            ),
            (
                "C:/Users/user/My Projects/",
                "C:/Users/user/My Projects",
            ),
            (
                "E:\\GameZ\\GTA VI\\",
                "E:\\GameZ\\GTA VI",
            ),
        )
        for raw_path, expected in cases:
            with self.subTest(path=raw_path):
                server = self.start()
                self.connect(server)
                self.add_listing(server, load_fixture("fs_list_windows.json"))
                created = self.add_create(server)

                code, out, err = self.run_cli(
                    [
                        "use",
                        "desktop",
                        "--new-dir",
                        raw_path,
                        "--title",
                        "My Projects",
                        "--json",
                    ]
                )

                self.assertEqual(code, 0, out + err)
                payload = json.loads(out)
                self.assertEqual(payload["directory"], expected)
                self.assertEqual(
                    self.last_fs_query(server), {"path": [expected]}
                )
                self.assertEqual(
                    created[0]["location"], {"directory": expected}
                )
                self.assertEqual(
                    self.portal.state_load()["directory"], expected
                )
                self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_use_new_dir_accepts_unc_path(self):
        server = self.start()
        self.connect(server)
        self.add_listing(server, load_fixture("fs_list_unc.json"))
        created = self.add_create(server)

        code, out, err = self.run_cli(
            [
                "use",
                "desktop",
                "--new-dir",
                "\\\\nas\\projects\\Ativos\\",
                "--json",
            ]
        )

        self.assertEqual(code, 0, out + err)
        expected = "\\\\nas\\projects\\Ativos"
        self.assertEqual(json.loads(out)["directory"], expected)
        self.assertEqual(self.last_fs_query(server), {"path": [expected]})
        self.assertEqual(created[0]["location"], {"directory": expected})
        self.assertEqual(self.portal.state_load()["directory"], expected)


if __name__ == "__main__":
    unittest.main()
