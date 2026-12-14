"""Base compartilhada para os testes de transporte com servidor mock."""

import json
from contextlib import redirect_stderr
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from cli_base import PortalCliTestCase, active_state, server_base
from mock_server import FIXTURE_TOKEN

HOST_CLOCK = 1765500000000


def idle_item(message_id, created, outcome="succeeded", error=None):
    data = {
        "id": message_id,
        "type": "idle",
        "time": {"created": created},
        "outcome": outcome,
    }
    if error is not None:
        data["error"] = error
    return data


def assistant_item(message_id, created, text="pong", finish="stop", **extra):
    data = {
        "id": message_id,
        "type": "assistant",
        "time": {"created": created},
        "content": [{"type": "text", "text": text}],
        "finish": finish,
    }
    data.update(extra)
    return data


def session_item(**extra):
    data = {
        "id": "ses_abc",
        "title": "Parser remoto",
        "location": {"directory": "/home/u/proj"},
        "time": {"created": 1000, "updated": 2000},
        "projectID": "proj-1",
    }
    data.update(extra)
    return data


def child_session_item(session_id="ses_child"):
    return session_item(id=session_id, title="Filha")


def permission_item(
    request_id="per_1",
    session_id="ses_abc",
    required=False,
    action="bash",
    resources=None,
):
    return {
        "id": request_id,
        "sessionID": session_id,
        "action": action,
        "resources": resources if resources is not None else ["echo teste"],
        "metadata": {"required": required},
    }


def form_item(form_id="frm_1", session_id="ses_abc"):
    return {
        "id": form_id,
        "sessionID": session_id,
        "title": "Qual abordagem?",
        "metadata": {"origin": "test"},
        "fields": [
            {
                "key": "color",
                "type": "string",
                "title": "Cor",
                "default": "red",
                "options": [
                    {"value": "red", "label": "Vermelho"},
                    {"value": "blue", "label": "Azul"},
                ],
            },
            {
                "key": "size",
                "type": "string",
                "title": "Tamanho",
                "when": [{"key": "color", "op": "eq", "value": "red"}],
                "hidden": True,
            },
            {
                "key": "tags",
                "type": "multiselect",
                "title": "Tags",
                "options": [
                    {"value": "a", "label": "A"},
                    {"value": "b", "label": "B"},
                ],
                "minItems": 1,
            },
            {
                "key": "notify",
                "type": "boolean",
                "title": "Notificar",
                "default": True,
            },
            {
                "key": "count",
                "type": "number",
                "title": "Quantidade",
                "minimum": 1,
                "maximum": 10,
            },
            {
                "key": "site",
                "type": "external",
                "title": "Site",
                "url": "https://example.com",
            },
        ],
    }


class TransportTestCase(PortalCliTestCase):
    def setUp(self):
        super().setUp()
        self.patch_portal("_POLL_INTERVAL", 0)

    def patch_portal(self, name, value):
        original = getattr(self.portal, name)
        setattr(self.portal, name, value)
        self.addCleanup(setattr, self.portal, name, original)
        return original

    def connect(self, server, **extra):
        self.add_instance(
            "desktop",
            server_base(server),
            token=FIXTURE_TOKEN,
            hostname="mock-host",
            version="2.5.1",
        )
        state = active_state(server, **extra)
        self.portal.state_write(state)
        return state

    def add_empty_forms(self, server, children=None):
        server.add_route(
            "GET",
            "/api/session",
            lambda handler, body: (200, {"data": children or [], "cursor": {}}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/permission",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/form",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/form",
            lambda handler, body: (
                200,
                {"location": {"directory": "/home/u/proj"}, "data": []},
            ),
        )

    def add_precheck_routes(self, server, children=None):
        self.add_empty_forms(server, children=children)
        server.add_route(
            "GET",
            "/api/session/ses_abc",
            lambda handler, body: (200, {"data": session_item()}),
        )

    def add_messages(self, server, baseline=None, idle=None, assistant=None):
        baseline_items = [] if baseline is None else [baseline]
        idle_items = [] if idle is None else [idle]
        if assistant is None:
            assistant_items = []
        elif isinstance(assistant, list):
            assistant_items = assistant
        else:
            assistant_items = [assistant]

        def handler(request, body):
            query = parse_qs(urlsplit(request.path).query)
            kind = (query.get("type") or [""])[0]
            limit = int((query.get("limit") or ["20"])[0])
            if kind == "idle":
                return 200, {"data": idle_items, "cursor": {}}
            if kind == "assistant":
                if limit == 1:
                    return 200, {"data": baseline_items, "cursor": {}}
                return 200, {"data": assistant_items, "cursor": {}}
            return 200, {"data": [], "cursor": {}}

        server.add_route("GET", "/api/session/ses_abc/message", handler)

    def add_prompt(self, server, status=200, payload=None, *, created=HOST_CLOCK):
        seen = {}

        def handler(request, body):
            seen["body"] = json.loads(body.decode("utf-8")) if body else None
            if status == 204:
                return 204, None
            return status, payload or {
                "data": {
                    "id": "msg_canonical",
                    "sessionID": "ses_abc",
                    "time": {"created": created},
                    "type": "user",
                    "payload": {"text": seen["body"]["text"]},
                    "delivery": "steer",
                }
            }

        server.add_route("POST", "/api/session/ses_abc/prompt", handler)
        return seen

    def add_empty_probes(self, server):
        self.add_empty_forms(server)
        server.add_route(
            "GET",
            "/api/experimental/job",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/ses_abc/inbox",
            lambda handler, body: (200, {"data": []}),
        )
        server.add_route(
            "GET",
            "/api/session/active",
            lambda handler, body: (200, {"data": {}}),
        )

    def add_wait(self, server, handler):
        server.add_route(
            "POST", "/api/experimental/session/ses_abc/wait", handler
        )

    def add_reply(self, server, path, status=204):
        seen = {}

        def handler(request, body):
            seen["body"] = json.loads(body.decode("utf-8")) if body else None
            return status, None

        server.add_route("POST", path, handler)
        return seen

    def assert_token_not_leaked(self, out, err):
        self.assertNotIn(FIXTURE_TOKEN, out + err)

    def run_cli_without_leak(self, argv, stdin_text=""):
        code, out, err = self.run_cli(argv, stdin_text)
        self.assert_token_not_leaked(out, err)
        return code, out, err

    def _run(self, func, *args, **kwargs):
        stderr = StringIO()
        result = None
        error = None
        with redirect_stderr(stderr):
            try:
                result = func(*args, **kwargs)
            except self.portal.PortalError as caught:
                error = caught
        return result, error, stderr.getvalue()

    def run_wait(self, state, **kwargs):
        return self._run(
            self.portal.wait_for_completion, state, self.session_id(), **kwargs
        )

    def run_send(self, state, text, retry=False):
        return self._run(self.portal.send_prompt, state, text, retry=retry)

    def session_id(self):
        return "ses_abc"
