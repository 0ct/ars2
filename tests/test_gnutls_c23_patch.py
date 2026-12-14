import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-mac/patch_gnutls_c23.py"
UPSTREAM = """PKG_NAME:=gnutls
PKG_VERSION:=3.8.5
PKG_RELEASE:=1
PKG_BUILD_FLAGS:=no-mips16
"""


class GnutlsC23PatchTest(unittest.TestCase):
    def patch(self, text):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "Makefile"
            path.write_text(text, encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            first = path.read_bytes()
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            self.assertEqual(path.read_bytes(), first)
            return first.decode("utf-8")

    def test_gnutls_uses_explicit_c23_mode(self):
        patched = self.patch(UPSTREAM)
        self.assertIn("PKG_RELEASE:=2\n", patched)
        self.assertIn("PKG_BUILD_FLAGS:=no-mips16\nTARGET_CFLAGS += -std=gnu23\n", patched)
        self.assertNotIn("\r", patched)

    def test_unknown_version_or_content_is_rejected(self):
        for text in ("PKG_RELEASE:=1\n", UPSTREAM.replace("3.8.5", "3.8.10")):
            with self.subTest(text=text), self.assertRaises(subprocess.CalledProcessError):
                self.patch(text)


if __name__ == "__main__":
    unittest.main()
