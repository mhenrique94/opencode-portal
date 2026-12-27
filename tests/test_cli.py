import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

from helpers import load_portal


class VersionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.portal = load_portal()

    def test_version_format(self):
        self.assertRegex(self.portal.VERSION, r"^\d+\.\d+\.\d+$")

    def test_main_version_prints_once(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = self.portal.main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), f"oc-portal {self.portal.VERSION}\n")
        self.assertEqual(stderr.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
