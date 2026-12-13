"""Base para os testes de CLI com HOME isolado e servidor mock."""

import os
import socket
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from helpers import load_portal, run_cli as _run_cli
from mock_server import start_server


class PortalCliTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.env = mock.patch.dict(
            os.environ, {"HOME": str(self.home), "OPENCODE_SESSION_ID": "chat-1"}
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.data_dir = self.home / ".local/share/opencode/remote"

    def run_cli(self, argv, stdin_text=""):
        return _run_cli(self.portal, argv, stdin_text)

    def start(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        return stack.enter_context(start_server())

    def token_path(self, alias="desktop"):
        return self.data_dir / f"{alias}.token"

    def add_instance(self, alias, url, token=None, hostname=None, version=None):
        self.portal.registry_upsert(
            alias,
            {
                "url": url,
                "token": f"{alias}.token",
                "hostname": hostname,
                "version": version,
                "pairedAt": "2026-12-13T00:00:00-03:00",
            },
        )
        if token is not None:
            self.portal.token_write(alias, token)
        return self.portal.registry_get(alias)


def server_base(server):
    return f"http://127.0.0.1:{server.server_address[1]}"


def active_state(server, **extra):
    data = {
        "alias": "desktop",
        "url": server_base(server),
        "tokenFile": "desktop.token",
        "sessionID": "ses_abc",
        "title": "Parser remoto",
        "directory": "/home/u/proj",
        "auto": True,
        "connectedAt": "2026-12-13T00:00:00-03:00",
    }
    data.update(extra)
    return data


def closed_base():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"
