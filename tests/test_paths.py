import unittest

from helpers import load_portal


class PathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def test_join_path_unix(self):
        self.assertEqual(self.portal.join_path("/a/b", "c"), "/a/b/c")
        self.assertEqual(self.portal.join_path("/a/b/", "c/"), "/a/b/c")
        self.assertEqual(self.portal.join_path("/", "a"), "/a")
        self.assertEqual(self.portal.join_path("/a/b", "../c"), "/a/c")
        self.assertEqual(self.portal.join_path("/a/b", ".."), "/a")
        self.assertEqual(self.portal.join_path("/", ".."), "/")

    def test_join_path_windows_backslash(self):
        self.assertEqual(self.portal.join_path("C:\\a\\b", "c"), "C:\\a\\b\\c")
        self.assertEqual(self.portal.join_path("C:\\", "a"), "C:\\a")
        self.assertEqual(
            self.portal.join_path("C:\\a\\b", "..\\..\\x"), "C:\\x"
        )
        self.assertEqual(
            self.portal.join_path("C:\\a\\b\\", "c\\"), "C:\\a\\b\\c"
        )

    def test_join_path_windows_forward_slash(self):
        self.assertEqual(self.portal.join_path("C:/a/b", "c/d"), "C:/a/b/c/d")
        self.assertEqual(self.portal.join_path("C:/", "a"), "C:/a")
        self.assertEqual(self.portal.join_path("C:/a/b", "../c"), "C:/a/c")

    def test_join_path_unc(self):
        self.assertEqual(
            self.portal.join_path("\\\\srv\\share\\a", "b"),
            "\\\\srv\\share\\a\\b",
        )
        self.assertEqual(
            self.portal.join_path("\\\\srv\\share", "a"),
            "\\\\srv\\share\\a",
        )
        self.assertEqual(
            self.portal.join_path("\\\\srv\\share\\a", ".."),
            "\\\\srv\\share",
        )

    def test_join_path_absolute_relative_wins(self):
        self.assertEqual(self.portal.join_path("/a/b", "/x/y/"), "/x/y")
        self.assertEqual(
            self.portal.join_path("C:\\a\\b", "E:\\x\\y\\"), "E:\\x\\y"
        )
        self.assertEqual(
            self.portal.join_path("/a/b", "\\\\srv\\share\\c"),
            "\\\\srv\\share\\c",
        )
        self.assertEqual(self.portal.join_path("C:\\a\\b", "D:/x"), "D:/x")

    def test_join_path_removes_trailing_separator_except_root(self):
        self.assertEqual(self.portal.join_path("/a/b/", ""), "/a/b")
        self.assertEqual(self.portal.join_path("/", ""), "/")
        self.assertEqual(self.portal.join_path("C:\\", ""), "C:\\")

    def test_parent_path_unix(self):
        self.assertEqual(self.portal.parent_path("/a/b/"), "/a")
        self.assertEqual(self.portal.parent_path("/a"), "/")
        self.assertEqual(self.portal.parent_path("/"), "/")

    def test_parent_path_windows(self):
        self.assertEqual(self.portal.parent_path("C:\\a\\b"), "C:\\a")
        self.assertEqual(self.portal.parent_path("C:\\a"), "C:\\")
        self.assertEqual(self.portal.parent_path("C:\\"), "C:\\")
        self.assertEqual(self.portal.parent_path("C:/a/b"), "C:/a")
        self.assertEqual(self.portal.parent_path("C:/a"), "C:/")
        self.assertEqual(self.portal.parent_path("C:/"), "C:/")

    def test_parent_path_unc(self):
        self.assertEqual(
            self.portal.parent_path("\\\\srv\\share\\a"), "\\\\srv\\share"
        )
        self.assertEqual(
            self.portal.parent_path("\\\\srv\\share"), "\\\\srv\\share"
        )

    def test_paths_normalize_dot_segments(self):
        self.assertEqual(self.portal.parent_path("/a/b/../c"), "/a")
        self.assertEqual(self.portal.parent_path("C:\\a\\..\\b"), "C:\\")


if __name__ == "__main__":
    unittest.main()
