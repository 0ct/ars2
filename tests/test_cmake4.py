import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-mac/patch_cmake4.py"
FIXTURES = {
    "lzo": """PKG_NAME:=lzo
PKG_VERSION:=2.10
PKG_RELEASE:=4

CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF
""",
    "tini": """PKG_NAME:=tini
PKG_VERSION:=0.19.0
PKG_RELEASE:=2

CMAKE_OPTIONS += -DTINI_VERSION_GIT='$(TINI_COMMIT)'
""",
    "libwebsockets": """PKG_NAME:=libwebsockets
PKG_VERSION:=4.3.3
PKG_RELEASE:=1

CMAKE_OPTIONS += -DLWS_WITH_ULOOP=ON
""",
    "ttyd": """PKG_NAME:=ttyd
PKG_VERSION:=1.7.3
PKG_RELEASE:=1

include $(INCLUDE_DIR)/cmake.mk
""",
    "lucihttp": """PKG_NAME:=lucihttp
PKG_RELEASE:=1

CMAKE_OPTIONS += \\
\t-DBUILD_TESTS=OFF
""",
    "rpcd-mod-luci": """PKG_NAME:=rpcd-mod-luci
PKG_VERSION:=20240305
PKG_RELEASE:=1

CMAKE_OPTIONS += \\
        -DLIBNL_LIBS=-lnl-tiny \\
""",
    "rpcd-mod-rrdns": """PKG_NAME:=rpcd-mod-rrdns
PKG_VERSION:=20170710

include $(INCLUDE_DIR)/cmake.mk
""",
}


class Cmake4PatchTest(unittest.TestCase):
    def patch(self, package, text):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / package / "Makefile"
            path.parent.mkdir()
            path.write_text(text, encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            first = path.read_bytes()
            subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
            self.assertEqual(path.read_bytes(), first)
            return first.decode("utf-8")

    def test_known_packages_are_patched_once(self):
        for package, release in (("lzo", 5), ("tini", 3), ("libwebsockets", 2), ("ttyd", 2), ("lucihttp", 2), ("rpcd-mod-luci", 2), ("rpcd-mod-rrdns", 2)):
            with self.subTest(package=package):
                patched = self.patch(package, FIXTURES[package])
                self.assertIn(f"PKG_RELEASE:={release}\n", patched)
                self.assertIn("-DCMAKE_POLICY_VERSION_MINIMUM=3.5\n", patched)
                self.assertEqual(patched.count("CMAKE_POLICY_VERSION_MINIMUM"), 1)
                self.assertNotIn("\r", patched)

    def test_every_registered_rule_is_applied(self):
        components = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))["components"]
        apply = (ROOT / "scripts/apply_ars2.sh").read_text(encoding="utf-8")
        for component in components:
            if component.get("local") == "scripts-mac/patch_cmake4.py":
                target = f'{component["upstream"]}/Makefile'
                with self.subTest(component=component["id"]):
                    self.assertIn(f'python3 "$ROOT/scripts-mac/patch_cmake4.py" {target}\n', apply)

    def test_unknown_package_or_content_is_rejected(self):
        for package, text in (("unknown", FIXTURES["lzo"]), ("lzo", "PKG_RELEASE:=4\n"), ("tini", FIXTURES["tini"].replace("0.19.0", "0.20.0"))):
            with self.subTest(package=package), self.assertRaises(subprocess.CalledProcessError):
                self.patch(package, text)


if __name__ == "__main__":
    unittest.main()
