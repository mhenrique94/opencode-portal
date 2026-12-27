"""Auditoria das permissões do armazenamento local (diretório 0700, arquivos 0600)."""

import stat
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest import mock

from cli_base import PortalCliTestCase

ACTIVE_STATE = {
    "alias": "desktop",
    "url": "https://desktop.example",
    "tokenFile": "desktop.token",
    "sessionID": "ses_abc",
    "title": "Teste",
    "directory": "/home/u/proj",
    "auto": True,
    "connectedAt": "2026-12-13T00:00:00-03:00",
}
QUEUE_ITEM = {"kind": "prompt", "id": "msg_a", "status": "in_flight"}


class PermissionsFsTest(PortalCliTestCase):
    def mode(self, path):
        return stat.S_IMODE(path.stat().st_mode)

    def create_storage_files(self):
        self.portal.registry_upsert(
            "desktop",
            {
                "url": "https://desktop.example",
                "token": "desktop.token",
                "hostname": "desktop-host",
                "version": "2.5.1",
            },
        )
        self.portal.token_write("desktop", "segredo-fixture")
        self.portal.state_write(dict(ACTIVE_STATE))
        self.portal.queue_append(dict(QUEUE_ITEM))
        return {
            "instances.json": self.data_dir / "instances.json",
            "token": self.data_dir / "desktop.token",
            "active": self.data_dir / "active-chat-1.json",
            "pending": self.data_dir / "pending-chat-1.json",
        }

    def test_storage_directory_and_files_are_private(self):
        self.assertFalse(self.data_dir.exists())
        paths = self.create_storage_files()

        self.assertEqual(self.mode(self.data_dir), 0o700)
        for name, path in paths.items():
            with self.subTest(file=name):
                self.assertTrue(path.is_file())
                self.assertEqual(self.mode(path), 0o600)

    def test_insecure_directory_is_corrected(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.chmod(0o755)

        self.create_storage_files()

        self.assertEqual(self.mode(self.data_dir), 0o700)
        self.assertEqual(self.mode(self.data_dir / "instances.json"), 0o600)

    def test_insecure_directory_refuses_when_chmod_fails(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.chmod(0o755)

        with mock.patch.object(Path, "chmod", side_effect=OSError("sem permissao")):
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.registry_upsert(
                    "desktop", {"url": "https://desktop.example"}
                )

        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertIn("0700", ctx.exception.message)
        self.assertEqual(self.mode(self.data_dir), 0o755)
        self.assertFalse((self.data_dir / "instances.json").exists())

    def test_insecure_files_are_corrected_to_0600(self):
        paths = self.create_storage_files()
        for path in paths.values():
            path.chmod(0o644)

        stderr = StringIO()
        with redirect_stderr(stderr):
            registry = self.portal.registry_load()
            token = self.portal.token_read("desktop")
            state = self.portal.state_load()
            queue = self.portal.queue_load()

        self.assertIn("desktop", registry)
        self.assertEqual(token, "segredo-fixture")
        self.assertEqual(state, ACTIVE_STATE)
        self.assertEqual(queue, [QUEUE_ITEM])
        warning = stderr.getvalue()
        self.assertIn("aviso", warning)
        self.assertIn("token de `desktop`", warning)
        self.assertNotIn("segredo-fixture", warning)
        for name, path in paths.items():
            with self.subTest(file=name):
                self.assertEqual(self.mode(path), 0o600)

    def test_insecure_files_refuse_when_chmod_fails(self):
        paths = self.create_storage_files()
        for path in paths.values():
            path.chmod(0o644)

        loaders = {
            "instances.json": self.portal.registry_load,
            "token": lambda: self.portal.token_read("desktop"),
            "active": self.portal.state_load,
            "pending": self.portal.queue_load,
        }
        for name, loader in loaders.items():
            with self.subTest(file=name):
                with mock.patch.object(
                    Path, "chmod", side_effect=OSError("sem permissao")
                ):
                    with self.assertRaises(self.portal.PortalError) as ctx:
                        loader()
                self.assertEqual(ctx.exception.kind, "invalid_state")
                self.assertIn("0600", ctx.exception.message)
                self.assertNotIn("segredo-fixture", ctx.exception.message)
                self.assertEqual(self.mode(paths[name]), 0o644)


if __name__ == "__main__":
    unittest.main()
