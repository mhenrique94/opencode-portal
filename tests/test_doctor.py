"""Testes do diagnóstico de paridade de comandos e skills (`doctor`)."""

import json
import os
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, active_state, closed_base, server_base
from mock_server import FIXTURE_TOKEN, FIXTURE_VERSION


class DoctorTest(PortalCliTestCase):
    def setUp(self):
        super().setUp()
        self.config_dir = self.home / ".config" / "opencode"
        self.commands_dir = self.config_dir / "commands"
        self.skills_dir = self.config_dir / "skills"
        self.commands_dir.mkdir(parents=True)
        self.skills_dir.mkdir(parents=True)

    def test_doctor_literal_dir_is_positional(self):
        lit = self.portal._Literal
        self.assertEqual(
            self.portal._parse_doctor_args([lit("--dir")]), ("--dir", None)
        )

    def write_command(self, name, content="corpo"):
        path = self.commands_dir / f"{name}.md"
        path.write_text(content, encoding="utf-8")
        return path

    def write_skill(self, dirname, name=None, content=None):
        path = self.skills_dir / dirname / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            content = f"---\nname: {name}\ndescription: teste\n---\ncorpo\n"
        path.write_text(content, encoding="utf-8")
        return path

    def connect(self, server, active=True, **state_extra):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version=FIXTURE_VERSION,
        )
        if active:
            self.portal.state_write(active_state(server, **state_extra))

    def add_host_lists(self, server, commands, skills):
        server.add_route(
            "GET",
            "/api/command",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [
                        {"name": name, "description": "comando"}
                        for name in commands
                    ],
                },
            ),
        )
        server.add_route(
            "GET",
            "/api/skill",
            lambda handler, body: (
                200,
                {
                    "location": {"directory": "/home/u/proj"},
                    "data": [
                        {"id": f"sk_{name}", "name": name}
                        for name in skills
                    ],
                },
            ),
        )

    def queries(self, server, route):
        return [
            parse_qs(urlsplit(raw).query)
            for raw in server.raw_paths
            if urlsplit(raw).path == route
        ]

    def test_json_compares_by_name_and_reports_gaps(self):
        server = self.start()
        self.connect(server)
        repo_commands = self.home / "repo" / "commands"
        repo_commands.mkdir(parents=True)
        docs_target = repo_commands / "docs.md"
        docs_target.write_text("corpo", encoding="utf-8")
        (self.commands_dir / "docs.md").symlink_to(docs_target)
        self.write_command("implement")
        self.write_command("review")
        self.write_command("portal")
        repo_skills = self.home / "repo" / "skills" / "docs"
        repo_skills.mkdir(parents=True)
        (repo_skills / "SKILL.md").write_text(
            '---\nname: "docs"\ndescription: docs\n---\ncorpo\n',
            encoding="utf-8",
        )
        (self.skills_dir / "docs-link").symlink_to(repo_skills)
        implement_target = self.home / "repo" / "SKILL.md"
        implement_target.write_text(
            "---\nname: implement\ndescription: impl\n---\ncorpo\n",
            encoding="utf-8",
        )
        self.skills_dir.joinpath("implement").mkdir()
        (self.skills_dir / "implement" / "SKILL.md").symlink_to(
            implement_target
        )
        self.write_skill("portal", "portal")
        self.add_host_lists(
            server,
            commands=["implement", "host-only", "portal"],
            skills=["implement", "host-only-skill", "portal"],
        )

        code, out, err = self.run_cli(["doctor", "desktop", "--json"])

        self.assertEqual(code, 0, out + err)
        payload = json.loads(out)
        self.assertEqual(
            payload,
            {
                "ok": True,
                "alias": "desktop",
                "directory": "/home/u/proj",
                "hostVersion": FIXTURE_VERSION,
                "local": {
                    "commands": ["docs", "implement", "review"],
                    "skills": ["docs", "implement"],
                },
                "host": {
                    "commands": ["host-only", "implement"],
                    "skills": ["host-only-skill", "implement"],
                },
                "missingOnHost": {
                    "commands": ["docs", "review"],
                    "skills": ["docs"],
                },
                "onlyOnHost": {
                    "commands": ["host-only"],
                    "skills": ["host-only-skill"],
                },
            },
        )
        self.assertEqual(
            self.queries(server, "/api/command"),
            [{"location[directory]": ["/home/u/proj"]}],
        )
        self.assertEqual(
            self.queries(server, "/api/skill"),
            [{"location[directory]": ["/home/u/proj"]}],
        )
        self.assertNotIn("portal", json.dumps(payload))
        self.assertNotIn(("GET", "/api/location"), server.requests)
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_global_query_without_active_state(self):
        server = self.start()
        self.connect(server, active=False)
        self.write_command("implement")
        self.add_host_lists(server, commands=[], skills=[])

        code, out, err = self.run_cli(["doctor", "desktop", "--json"])

        self.assertEqual(code, 0, out + err)
        payload = json.loads(out)
        self.assertIsNone(payload["directory"])
        self.assertEqual(payload["missingOnHost"]["commands"], ["implement"])
        self.assertEqual(self.queries(server, "/api/command"), [{}])
        self.assertEqual(self.queries(server, "/api/skill"), [{}])
        raw_command = [
            raw
            for raw in server.raw_paths
            if urlsplit(raw).path == "/api/command"
        ]
        self.assertEqual(raw_command, ["/api/command"])

    def test_works_without_chat_env_and_with_dir(self):
        server = self.start()
        self.connect(server, active=False)
        self.add_host_lists(server, commands=[], skills=[])

        with mock.patch.dict(os.environ):
            os.environ.pop("OPENCODE_SESSION_ID", None)
            code, out, err = self.run_cli(
                ["doctor", "desktop", "--dir", "/srv/outro/", "--json"]
            )

        self.assertEqual(code, 0, out + err)
        payload = json.loads(out)
        self.assertEqual(payload["directory"], "/srv/outro")
        self.assertEqual(
            self.queries(server, "/api/command"),
            [{"location[directory]": ["/srv/outro"]}],
        )

    def test_dir_overrides_active_directory(self):
        server = self.start()
        self.connect(server, directory="/home/u/proj")
        self.add_host_lists(server, commands=[], skills=[])

        code, out, _ = self.run_cli(
            ["doctor", "desktop", "--dir", "/srv/outro", "--json"]
        )

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["directory"], "/srv/outro")
        self.assertEqual(
            self.queries(server, "/api/skill"),
            [{"location[directory]": ["/srv/outro"]}],
        )

    def test_active_alias_uses_current_registry_url(self):
        server = self.start()
        self.connect(server, url=closed_base())
        self.add_host_lists(server, commands=["implement"], skills=[])

        code, out, err = self.run_cli(["doctor", "desktop", "--json"])

        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads(out)["host"]["commands"], ["implement"])
        self.assertIn(("GET", "/api/command"), server.requests)

    def test_active_alias_falls_back_to_state_url_with_warning(self):
        argvs = (
            ["doctor", "desktop", "--json"],
            ["doctor", "desktop", "--dir", "/srv/outro", "--json"],
        )
        for argv in argvs:
            with self.subTest(argv=argv):
                server = self.start()
                self.connect(server)
                self.add_host_lists(server, commands=["implement"], skills=[])
                (self.data_dir / "instances.json").unlink()

                code, out, err = self.run_cli(argv)

                self.assertEqual(code, 0, out + err)
                self.assertEqual(
                    json.loads(out)["host"]["commands"], ["implement"]
                )
                self.assertIn("não está mais no registro", err)
                self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_invalid_usage_and_unknown_alias_make_no_http(self):
        server = self.start()
        self.add_instance("desktop", server_base(server), token=FIXTURE_TOKEN)
        invalid = (
            ["doctor"],
            ["doctor", "desktop", "--dir"],
            ["doctor", "desktop", "--dir", "relativo", "--json"],
            ["doctor", "desktop", "--dir", "~/x", "--json"],
            ["doctor", "desktop", "--dir", "/srv", "extra", "--json"],
            ["doctor", "desktop", "--desconhecida", "--json"],
        )
        for argv in invalid:
            with self.subTest(argv=argv):
                code, out, err = self.run_cli(argv)
                self.assertEqual(code, 2, out + err)
                if "--json" in argv:
                    self.assertEqual(
                        json.loads(out)["error"]["kind"], "invalid_usage"
                    )
        code, out, _ = self.run_cli(["doctor", "nope", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["error"]["kind"], "unknown_alias")
        self.assertEqual(server.requests, [])

    def test_text_lists_gaps_version_and_scope(self):
        server = self.start()
        self.connect(server)
        self.write_command("implement")
        self.write_command("review")
        self.write_skill("docs", "docs")
        self.add_host_lists(
            server,
            commands=["host-only"],
            skills=["host-skill"],
        )

        code, out, err = self.run_cli(["doctor", "desktop"])

        self.assertEqual(code, 0, out + err)
        for expected in (
            "desktop",
            FIXTURE_VERSION,
            "/home/u/proj",
            "implement",
            "review",
            "docs",
            "host-only",
            "host-skill",
            "faltam no host",
            "só existem no host",
            "por nome",
            "dependências",
            "scripts",
        ):
            self.assertIn(expected, out)
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def test_missing_host_version_is_null(self):
        server = self.start()
        self.connect(server)
        server.add_route(
            "GET", "/api/info", lambda handler, body: (200, {"hostname": "x"})
        )
        server.add_route(
            "GET",
            "/api/command",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/skill",
            lambda handler, body: (200, {"data": []}),
        )

        code, out, _ = self.run_cli(["doctor", "desktop", "--json"])

        self.assertEqual(code, 0)
        self.assertIsNone(json.loads(out)["hostVersion"])

    def test_malformed_host_list_is_remote_error(self):
        server = self.start()
        self.connect(server)
        server.add_route(
            "GET",
            "/api/command",
            lambda handler, body: (200, {"data": "nope"}),
        )
        server.add_route(
            "GET",
            "/api/skill",
            lambda handler, body: (200, {"data": []}),
        )

        code, out, _ = self.run_cli(["doctor", "desktop", "--json"])

        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["error"]["kind"], "remote_error")

    def test_unauthorized_exits_3_without_leaking_token(self):
        server = self.start()
        self.add_instance(
            "desktop", server_base(server), token="token-errado"
        )
        self.portal.state_write(active_state(server))

        code, out, err = self.run_cli(["doctor", "desktop", "--json"])

        self.assertEqual(code, 3, out + err)
        self.assertEqual(json.loads(out)["error"]["kind"], "unauthorized")
        self.assertNotIn("token-errado", out + err)
        self.assertNotIn(FIXTURE_TOKEN, out + err)


if __name__ == "__main__":
    unittest.main()
