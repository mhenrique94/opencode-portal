"""Cenário HTTP completo reutilizado pelos testes ponta a ponta e de vazamento."""

import json
from urllib.parse import parse_qs, urlsplit

from cli_base import server_base
from transport_base import (
    HOST_CLOCK,
    TransportTestCase,
    assistant_item,
    idle_item,
    session_item,
)


class PortalScenario:
    """Simula uma sessão do host com prompts, comandos, formulário e permissão."""

    def __init__(self, server, *, session_id="ses_abc", title="Parser remoto"):
        self.server = server
        self.session_id = session_id
        self.title = title
        self.turn = 0
        self.pending_form = None
        self.pending_permission = None
        self.assistants = [
            assistant_item("msg_base", HOST_CLOCK - 100, text="resposta antiga")
        ]
        self.idles = [idle_item("msg_idle_base", HOST_CLOCK - 100)]
        self.prompts = []
        self.commands = []
        self.form_replies = []
        self.permission_replies = []
        self._install()

    def _path(self, suffix):
        return f"/api/session/{self.session_id}{suffix}"

    def _install(self):
        server = self.server
        server.add_route("GET", "/api/session", self._sessions)
        server.add_route("GET", self._path(""), self._session)
        server.add_route("GET", self._path("/form"), self._form)
        server.add_route("GET", self._path("/permission"), self._permission)
        server.add_route("GET", "/api/form", self._global_form)
        server.add_route("GET", self._path("/message"), self._messages)
        server.add_route("POST", self._path("/prompt"), self._prompt)
        server.add_route("POST", self._path("/command"), self._command)
        server.add_route(
            "POST",
            f"/api/experimental/session/{self.session_id}/wait",
            lambda handler, body: (204, None),
        )
        server.add_route(
            "GET",
            "/api/experimental/job",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET", self._path("/inbox"), lambda handler, body: (200, {"data": []})
        )
        server.add_route(
            "GET",
            "/api/session/active",
            lambda handler, body: (200, {"data": {}}),
        )
        server.add_route(
            "POST", self._path("/form/frm_1/reply"), self._form_reply
        )
        server.add_route(
            "POST",
            self._path("/permission/per_1/reply"),
            self._permission_reply,
        )

    def _sessions(self, handler, body):
        return 200, {
            "data": [session_item(id=self.session_id, title=self.title)],
            "cursor": {},
        }

    def _session(self, handler, body):
        return 200, {"data": session_item(id=self.session_id, title=self.title)}

    def _form(self, handler, body):
        items = [self.pending_form] if self.pending_form else []
        return 200, {"data": items}

    def _permission(self, handler, body):
        items = [self.pending_permission] if self.pending_permission else []
        return 200, {"data": items}

    def _global_form(self, handler, body):
        return 200, {
            "location": {"directory": "/home/u/proj"},
            "data": [],
        }

    def _messages(self, handler, body):
        query = parse_qs(urlsplit(handler.path).query)
        kind = (query.get("type") or [""])[0]
        limit = int((query.get("limit") or ["20"])[0])
        source = self.idles if kind == "idle" else self.assistants
        ordered = sorted(
            source,
            key=lambda item: item.get("time", {}).get("created", 0),
            reverse=True,
        )
        return 200, {"data": ordered[:limit], "cursor": {}}

    def _next_turn(self):
        self.turn += 1
        created = HOST_CLOCK + 1000 * self.turn
        self.idles.append(idle_item(f"msg_idle_{self.turn}", created + 10))
        self.assistants.append(
            assistant_item(
                f"msg_answer_{self.turn}", created + 10, text=f"resposta {self.turn}"
            )
        )
        return created

    def _prompt(self, handler, body):
        payload = json.loads(body.decode("utf-8"))
        created = self._next_turn()
        self.prompts.append(payload)
        return 200, {
            "data": {
                "id": payload["id"],
                "sessionID": self.session_id,
                "time": {"created": created},
                "type": "user",
                "payload": {"text": payload["text"]},
                "delivery": "steer",
            }
        }

    def _command(self, handler, body):
        payload = json.loads(body.decode("utf-8"))
        self._next_turn()
        self.commands.append(payload)
        return 204, None

    def _form_reply(self, handler, body):
        payload = json.loads(body.decode("utf-8"))
        self.form_replies.append(payload)
        self.pending_form = None
        return 204, None

    def _permission_reply(self, handler, body):
        payload = json.loads(body.decode("utf-8"))
        self.permission_replies.append(payload)
        self.pending_permission = None
        return 204, None


class PortalScenarioTestCase(TransportTestCase):
    """Caso de teste com cenário completo e link de pareamento liberado."""

    def setUp(self):
        super().setUp()
        self.server = self.start()
        self.scenario = PortalScenario(self.server)
        self.patch_portal("_host_is_loopback", lambda url: False)
        self.base = server_base(self.server)
