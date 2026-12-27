import json
import os
import stat
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest import mock

import fcntl

from helpers import load_portal


class StorageTest(unittest.TestCase):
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

    def mode(self, path):
        return stat.S_IMODE(path.stat().st_mode)

    def write_raw(self, name, data):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / name
        path.write_bytes(data)
        path.chmod(0o600)
        return path

    def test_registry_absent_is_empty_and_upsert_creates_secure_files(self):
        self.assertEqual(self.portal.registry_load(), {})

        entry = {
            "url": "https://desktop.opentunnel.xyz",
            "token": "desktop.token",
            "hostname": "desktop-host",
            "version": "2.5.1",
        }
        self.portal.registry_upsert("desktop", entry)

        path = self.data_dir / "instances.json"
        self.assertTrue(path.exists())
        self.assertEqual(self.mode(path), 0o600)
        self.assertEqual(self.mode(self.data_dir), 0o700)

        registry = self.portal.registry_load()
        self.assertEqual(registry["desktop"]["alias"], "desktop")
        self.assertEqual(registry["desktop"]["url"], entry["url"])
        self.assertEqual(self.portal.registry_get("desktop")["version"], "2.5.1")

    def test_registry_invalid_json_is_not_overwritten(self):
        path = self.write_raw("instances.json", b"{nao-e-json")

        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.registry_load()
        self.assertEqual(ctx.exception.kind, "invalid_state")

        with self.assertRaises(self.portal.PortalError):
            self.portal.registry_upsert("desktop", {"url": "https://example.test"})
        self.assertEqual(path.read_bytes(), b"{nao-e-json")

    def test_registry_unknown_alias_raises(self):
        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.registry_get("fantasma")
        self.assertEqual(ctx.exception.kind, "unknown_alias")

    def test_registry_upsert_waits_for_registry_lock(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        lock_path = self.data_dir / ".registry.lock"
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        started = threading.Event()

        def upsert():
            started.set()
            self.portal.registry_upsert("desktop", {"url": "https://desktop.example"})

        thread = threading.Thread(target=upsert, daemon=True)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            thread.start()
            self.assertTrue(started.wait(2))
            thread.join(timeout=0.2)
            self.assertTrue(thread.is_alive())
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertIn("desktop", self.portal.registry_load())

    def test_registry_token_file_is_derived_from_alias(self):
        self.assertEqual(
            self.portal.registry_token_file("desktop"),
            self.data_dir / "desktop.token",
        )
        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.registry_token_file("../escape")
        self.assertEqual(ctx.exception.kind, "invalid_usage")

    def test_token_roundtrip_is_private(self):
        path = self.portal.token_write("desktop", "segredo-fixture")

        self.assertEqual(path, self.data_dir / "desktop.token")
        self.assertEqual(self.mode(path), 0o600)
        self.assertEqual(self.portal.token_read("desktop"), "segredo-fixture")

    def test_token_read_fixes_insecure_permissions_with_warning(self):
        path = self.portal.token_write("desktop", "segredo-fixture")
        path.chmod(0o644)

        stderr = StringIO()
        with redirect_stderr(stderr):
            value = self.portal.token_read("desktop")

        self.assertEqual(value, "segredo-fixture")
        self.assertEqual(self.mode(path), 0o600)
        self.assertIn("aviso", stderr.getvalue())

    def test_token_read_refuses_when_chmod_fails(self):
        path = self.portal.token_write("desktop", "segredo-fixture")
        path.chmod(0o644)

        with mock.patch.object(Path, "chmod", side_effect=OSError("sem permissao")):
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.token_read("desktop")

        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertNotIn("segredo-fixture", str(ctx.exception))

    def test_reads_correct_insecure_directory_mode(self):
        self.write_raw("instances.json", b"{}")
        self.data_dir.chmod(0o755)

        self.assertEqual(self.portal.registry_load(), {})
        self.assertEqual(self.mode(self.data_dir), 0o700)

    def test_reads_refuse_when_directory_chmod_fails(self):
        self.write_raw("instances.json", b"{}")
        self.data_dir.chmod(0o755)

        with mock.patch.object(Path, "chmod", side_effect=OSError("sem permissao")):
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.registry_load()

        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertIn("0700", ctx.exception.message)
        self.assertEqual(self.mode(self.data_dir), 0o755)

    def test_token_read_corrects_insecure_directory_mode(self):
        self.portal.token_write("desktop", "segredo-fixture")
        self.data_dir.chmod(0o755)

        self.assertEqual(self.portal.token_read("desktop"), "segredo-fixture")
        self.assertEqual(self.mode(self.data_dir), 0o700)

    def test_token_read_refuses_when_directory_chmod_fails(self):
        self.portal.token_write("desktop", "segredo-fixture")
        self.data_dir.chmod(0o755)

        with mock.patch.object(Path, "chmod", side_effect=OSError("sem permissao")):
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.token_read("desktop")

        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertIn("0700", ctx.exception.message)
        self.assertNotIn("segredo-fixture", str(ctx.exception))

    def test_token_read_rejects_multiline_file(self):
        self.write_raw("desktop.token", b"linha1\nlinha2\n")

        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.token_read("desktop")

        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertNotIn("linha1", str(ctx.exception))

    def test_token_write_is_atomic_and_cleans_temp_on_failure(self):
        self.portal.token_write("desktop", "antigo")

        with mock.patch("os.replace", side_effect=OSError("falha simulada")):
            with self.assertRaises(OSError):
                self.portal.token_write("desktop", "novo")

        self.assertEqual(self.portal.token_read("desktop"), "antigo")
        self.assertEqual(
            sorted(path.name for path in self.data_dir.iterdir()),
            ["desktop.token"],
        )

    def test_state_key_requires_safe_session_id(self):
        self.assertEqual(self.portal.state_key(), "chat-1")
        self.assertEqual(
            self.portal.state_path(), self.data_dir / "active-chat-1.json"
        )

        with mock.patch.dict(os.environ, {"OPENCODE_SESSION_ID": "../escape"}):
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.state_key()
        self.assertEqual(ctx.exception.kind, "invalid_usage")

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OPENCODE_SESSION_ID", None)
            with self.assertRaises(self.portal.PortalError) as ctx:
                self.portal.state_key()
        self.assertEqual(ctx.exception.kind, "invalid_usage")

    def test_state_roundtrip_and_remove(self):
        self.assertEqual(self.portal.state_load(), {})

        data = {"alias": "desktop", "auto": True, "sessionID": "ses_abc"}
        self.portal.state_write(data)

        path = self.data_dir / "active-chat-1.json"
        self.assertEqual(self.mode(path), 0o600)
        self.assertEqual(self.portal.state_load(), data)

        self.portal.state_remove()
        self.assertFalse(path.exists())
        self.portal.state_remove()
        self.assertEqual(self.portal.state_load(), {})

    def test_state_invalid_json_reports_clear_error(self):
        self.write_raw("active-chat-1.json", b"[]")

        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.state_load()
        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertIn("off", ctx.exception.message)

    def test_queue_fifo_and_removes_file_when_empty(self):
        self.assertEqual(self.portal.queue_load(), [])

        first = {"kind": "prompt", "id": "msg_a", "status": "in_flight"}
        second = {"kind": "prompt", "id": "msg_b", "status": "queued"}
        self.portal.queue_append(first)
        self.portal.queue_append(second)

        path = self.data_dir / "pending-chat-1.json"
        self.assertEqual(self.mode(path), 0o600)
        self.assertEqual(self.portal.queue_first(), first)

        self.portal.queue_remove("msg_a")
        self.assertEqual(self.portal.queue_first(), second)

        self.portal.queue_remove("msg_b")
        self.assertFalse(path.exists())
        self.assertEqual(self.portal.queue_load(), [])
        self.portal.queue_clear()
        self.assertEqual(self.portal.queue_load(), [])

    def test_queue_save_empty_removes_file(self):
        self.portal.queue_append({"kind": "prompt", "id": "msg_a"})
        path = self.data_dir / "pending-chat-1.json"
        self.assertTrue(path.exists())

        self.portal.queue_save([])

        self.assertFalse(path.exists())
        self.assertIsNone(self.portal.queue_first())

    def test_queue_invalid_json_reports_clear_error(self):
        self.write_raw("pending-chat-1.json", b'{"items": "nope"}')

        with self.assertRaises(self.portal.PortalError) as ctx:
            self.portal.queue_load()
        self.assertEqual(ctx.exception.kind, "invalid_state")

    def test_lock_files_insecure_mode_are_corrected(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        cases = (
            (".state-chat-1.lock", self.portal._chat_lock),
            (".registry.lock", self.portal._registry_lock),
        )
        for name, lock in cases:
            with self.subTest(lock=name):
                path = self.data_dir / name
                path.write_text("")
                path.chmod(0o644)
                with lock():
                    pass
                self.assertEqual(self.mode(path), 0o600)

    def test_lock_file_refuses_when_chmod_fails(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / ".registry.lock"
        path.write_text("")
        path.chmod(0o644)

        with mock.patch.object(os, "fchmod", side_effect=OSError("sem permissao")):
            with self.assertRaises(self.portal.PortalError) as ctx:
                with self.portal._registry_lock():
                    pass

        self.assertEqual(ctx.exception.kind, "invalid_state")
        self.assertIn("0600", ctx.exception.message)
        self.assertEqual(self.mode(path), 0o644)

    def test_generated_ids_have_expected_format(self):
        session_id = self.portal.gen_session_id()
        message_id = self.portal.gen_message_id()

        self.assertRegex(session_id, r"^ses_[0-9a-f]{32}$")
        self.assertRegex(message_id, r"^msg_[0-9a-f]{32}$")
        self.assertIsNone(self.portal.validate_session_id(session_id))
        self.assertIsNone(self.portal.validate_message_id(message_id))
        self.assertNotEqual(session_id, self.portal.gen_session_id())


if __name__ == "__main__":
    unittest.main()
