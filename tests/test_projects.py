import json
import unittest
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, server_base
from mock_server import FIXTURE_TOKEN


def project(project_id, canonical, name="Projeto", active=1765000000000):
    return {
        "id": project_id,
        "canonical": canonical,
        "name": name,
        "time": {"created": 1765000000000, "active": active},
    }


class ProjectsTest(PortalCliTestCase):
    def add_projects(self, server, projects):
        server.add_route(
            "GET", "/api/project", lambda handler, body: (200, projects)
        )

    def last_query(self, server):
        return parse_qs(urlsplit(server.raw_paths[-1]).query)

    def test_json_excludes_global_and_sorts_by_active_desc(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_projects(
            server,
            [
                project("p-old", "/home/u/old", "Antigo", active=1764000000000),
                project("global", "/home/u", "Home", active=1769000000000),
                project("p-new", "/home/u/new", "Novo", active=1766000000000),
            ],
        )

        code, out, err = self.run_cli(["projects", "desktop", "--json"])

        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(
            [item["id"] for item in payload["projects"]], ["p-new", "p-old"]
        )
        self.assertEqual(
            payload["projects"][0],
            {
                "id": "p-new",
                "name": "Novo",
                "canonical": "/home/u/new",
                "active": 1766000000000,
            },
        )
        self.assertEqual(self.last_query(server), {"archived": ["false"]})
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_text_shows_only_five_most_recent(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        projects = [
            project(
                f"p-{index}",
                f"/home/u/p{index}",
                f"Projeto {index}",
                active=1765000000000 + index,
            )
            for index in range(7)
        ]
        self.add_projects(server, projects)

        code, out, _ = self.run_cli(["projects", "desktop"])

        self.assertEqual(code, 0)
        for index in range(2, 7):
            self.assertIn(f"Projeto {index}", out)
        self.assertNotIn("Projeto 0", out)
        self.assertNotIn("Projeto 1", out)

    def test_missing_name_falls_back_to_canonical_in_text(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_projects(server, [project("p-1", "/home/u/sem-nome", name=None)])

        code, out, _ = self.run_cli(["projects", "desktop"])

        self.assertEqual(code, 0)
        self.assertEqual(out.count("/home/u/sem-nome"), 1)

    def test_empty_list_text_is_clear(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        self.add_projects(server, [])

        code, out, _ = self.run_cli(["projects", "desktop"])

        self.assertEqual(code, 0)
        self.assertIn("nenhum", out)

    def test_unknown_alias_exits_2_without_http(self):
        code, out, _ = self.run_cli(["projects", "nope", "--json"])

        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "unknown_alias")

    def test_unauthorized_token_exits_3(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token="token-errado")

        code, out, _ = self.run_cli(["projects", "desktop", "--json"])

        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["error"]["kind"], "unauthorized")


if __name__ == "__main__":
    unittest.main()
