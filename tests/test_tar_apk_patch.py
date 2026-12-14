import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-mac/patch_tar_apk.py"
UPSTREAM = """PKG_NAME:=tar
PKG_VERSION:=1.35
PKG_RELEASE:=1

define Package/tar
  DEPENDS:=+PACKAGE_TAR_POSIX_ACL:libacl +PACKAGE_TAR_XATTR:libattr +PACKAGE_TAR_BZIP2:bzip2
  EXTRA_DEPENDS:=$(if $(CONFIG_PACKAGE_TAR_XZ),xz)
endef

define Package/tar/config
	config PACKAGE_TAR_XZ
			select PACKAGE_xz-utils
			select PACKAGE_xz
endef
"""


class TarApkPatchTest(unittest.TestCase):
    def patch(self, text):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "Makefile"
            path.write_text(text, encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            first = path.read_bytes()
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            self.assertEqual(path.read_bytes(), first)
            return first.decode("utf-8")

    def test_xz_uses_conditional_normal_dependency(self):
        patched = self.patch(UPSTREAM)
        self.assertIn("PKG_RELEASE:=2\n", patched)
        self.assertIn("+PACKAGE_TAR_BZIP2:bzip2\n", patched)
        self.assertNotIn("EXTRA_DEPENDS", patched)
        self.assertIn("\t\t\tselect PACKAGE_xz-utils\n\t\t\tselect PACKAGE_xz\n", patched)
        self.assertNotIn("\r", patched)

    def test_unknown_upstream_content_is_rejected(self):
        for text in ("PKG_RELEASE:=1\n", UPSTREAM.replace("1.35", "1.36")):
            with self.subTest(text=text), self.assertRaises(subprocess.CalledProcessError):
                self.patch(text)


if __name__ == "__main__":
    unittest.main()
