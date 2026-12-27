import unittest

from helpers import load_portal


class ValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def assert_invalid(self, func, value, kind="invalid_usage"):
        with self.assertRaises(self.portal.PortalError) as ctx:
            func(value)
        self.assertEqual(ctx.exception.kind, kind)

    def test_is_number_rejects_bool(self):
        self.assertTrue(self.portal._is_number(1))
        self.assertTrue(self.portal._is_number(1.5))
        self.assertFalse(self.portal._is_number(True))
        self.assertFalse(self.portal._is_number(False))
        self.assertFalse(self.portal._is_number("1"))
        self.assertFalse(self.portal._is_number(None))

    def test_alias_accepts_lowercase_slug(self):
        for alias in ("a", "0", "desktop", "a1-b2-c3"):
            with self.subTest(alias=alias):
                self.assertIsNone(self.portal.validate_alias(alias))

    def test_alias_rejects_invalid_values(self):
        for alias in ("", "PC", "-pc", "pc_mh", "pc mh", "..", "a/b", "á"):
            with self.subTest(alias=alias):
                self.assert_invalid(self.portal.validate_alias, alias)

    def test_session_id_accepts_ses_prefix(self):
        for session_id in ("ses_abc", "sesABC", "ses-1", "ses_"):
            with self.subTest(session_id=session_id):
                self.assertIsNone(self.portal.validate_session_id(session_id))

    def test_session_id_rejects_invalid_values(self):
        for session_id in ("", "ses", "abc", "ses abc", "ses/abc", "msg_abc"):
            with self.subTest(session_id=session_id):
                self.assert_invalid(self.portal.validate_session_id, session_id)

    def test_message_id_accepts_msg_prefix(self):
        for message_id in ("msg_abc", "msg_a-b_c"):
            with self.subTest(message_id=message_id):
                self.assertIsNone(self.portal.validate_message_id(message_id))

    def test_message_id_rejects_invalid_values(self):
        for message_id in ("", "msg", "msg-abc", "msg_abc/def", "MSG_abc"):
            with self.subTest(message_id=message_id):
                self.assert_invalid(self.portal.validate_message_id, message_id)

    def test_command_name_accepts_namespaced_names(self):
        for name in ("implement", "opsx:archive", "a/b", "a/b/c", "foo_bar", "cmd:sub-name"):
            with self.subTest(name=name):
                self.assertIsNone(self.portal.validate_command_name(name))

    def test_command_name_rejects_initial_slash_and_spaces(self):
        for name in ("", "/implement", "implement/", "a//b", "a b", "a.b", "a\nb"):
            with self.subTest(name=name):
                self.assert_invalid(self.portal.validate_command_name, name)

    def test_state_key_accepts_safe_filenames(self):
        for value in ("ses_abc", "abc", "A-1_2.3", "a.b"):
            with self.subTest(value=value):
                self.assertIsNone(self.portal.validate_state_key(value))

    def test_state_key_rejects_traversal_and_separators(self):
        for value in ("", ".abc", "a/b", "a..b", "..", "a b", "a\nb"):
            with self.subTest(value=value):
                self.assert_invalid(self.portal.validate_state_key, value)

    def test_host_path_accepts_absolute_unix_and_windows(self):
        for path in (
            "/",
            "/a/b",
            "/a/b/",
            "C:\\",
            "C:\\a\\b",
            "C:/",
            "C:/a/b",
            "\\\\srv\\share",
            "\\\\srv\\share\\a",
            "//srv/share",
        ):
            with self.subTest(path=path):
                self.assertIsNone(self.portal.validate_host_path(path))

    def test_host_path_rejects_tilde_and_relative_paths(self):
        for path in ("", "~", "~/a", "a/b", "./a", "../a", "C:", "C:relative", "\\\\srv", "srv\\share"):
            with self.subTest(path=path):
                self.assert_invalid(self.portal.validate_host_path, path)


if __name__ == "__main__":
    unittest.main()
