import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "patch_ars2_sysupgrade_ui", ROOT / "scripts-mac/patch_ars2_sysupgrade_ui.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SysupgradeUiPatchTest(unittest.TestCase):
    def test_const_and_var_upstream_keep_full_validation(self):
        for keyword in ("const", "var"):
            with self.subTest(keyword=keyword), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "flash.js"
                menu = root / "menu.json"
                declaration = MODULE.declaration.replace("const ", f"{keyword} ", 1)
                timeout = MODULE.timeout.replace("const ", f"{keyword} ", 1)
                source.write_text(
                    "\n".join(
                        (
                            declaration,
                            MODULE.validation,
                            MODULE.test,
                            timeout,
                            "'192.168.1.1' '192.168.1.1' '192.168.1.1'",
                        )
                    ),
                    encoding="utf-8",
                )
                menu.write_text('{"path": "system/flash"}\n', encoding="utf-8")
                with mock.patch.object(sys, "argv", [str(SPEC.origin), str(source), str(menu)]):
                    MODULE.main()
                output = source.with_name("flash_ars2.js").read_text(encoding="utf-8")
                self.assertNotIn("callSystemValidateFirmwareImage = rpc.declare", output)
                self.assertIn(MODULE.validated, output)
                self.assertIn(MODULE.tested, output)
                self.assertIn("L.env.rpctimeout = 120", output)
                self.assertNotIn("192.168.1.1", output)
                self.assertEqual(output.count("192.168.100.1"), 3)
                self.assertIn("system/flash_ars2", menu.read_text(encoding="utf-8"))

    def test_unknown_upstream_content_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "flash.js"
            menu = root / "menu.json"
            source.write_text("unexpected\n", encoding="utf-8")
            menu.write_text('{"path": "system/flash"}\n', encoding="utf-8")
            with mock.patch.object(sys, "argv", [str(SPEC.origin), str(source), str(menu)]):
                with self.assertRaises(SystemExit):
                    MODULE.main()
            self.assertFalse(source.with_name("flash_ars2.js").exists())


if __name__ == "__main__":
    unittest.main()
