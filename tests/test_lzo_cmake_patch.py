import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-mac/patch_lzo_cmake.py"
UPSTREAM_MAKEFILE = """PKG_NAME:=lzo
PKG_VERSION:=2.10
PKG_RELEASE:=4

CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF
"""


class LzoCmakePatchTest(unittest.TestCase):
    def patch(self, text):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "Makefile"
            path.write_text(text, encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            first = path.read_bytes()
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            self.assertEqual(path.read_bytes(), first)
            return first.decode("utf-8")

    def test_upstream_makefile_is_patched_once(self):
        patched = self.patch(UPSTREAM_MAKEFILE)
        self.assertIn("PKG_RELEASE:=5\n", patched)
        self.assertIn("\t-DBUILD_TESTING=OFF \\\n\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5\n", patched)
        self.assertEqual(patched.count("CMAKE_POLICY_VERSION_MINIMUM"), 1)
        self.assertNotIn("\r", patched)

    def test_unknown_release_or_cmake_options_are_rejected(self):
        for text in ("PKG_RELEASE:=4\n", "PKG_RELEASE:=99\n"):
            with self.subTest(text=text), self.assertRaises(subprocess.CalledProcessError):
                self.patch(text)


if __name__ == "__main__":
    unittest.main()
